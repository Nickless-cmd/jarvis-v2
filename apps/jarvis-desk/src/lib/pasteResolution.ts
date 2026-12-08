/**
 * Én resolver for en paste-reference: lokalt FØRST, så serveren.
 *
 * Lokalt kendt (afsendt fra denne maskine, eller stadig i kladden) → teksten vises straks, og
 * der gøres INGET netværkskald — ens i Chat og Code Mode, fordi begge renderer via samme chip.
 * Ellers (anden enhed, ældre historik) → autoriseret `GET /paste/{id}`.
 *
 * - Samtidige opslag af samme reference deles om ét kald (coalescing).
 * - Serverens tekst caches IKKE lokalt: historik fra andre enheder må ikke havne ukrypteret
 *   i IndexedDB uden et ejerskabs-/retentions-valg. Kun det vi selv har oprettet findes lokalt.
 * - Fejl er typede, så UI'et kan sige hvad der er galt og tilbyde «prøv igen».
 */
import type { ApiConfig } from './api'
import type { LocalPasteStore } from './localPasteStore'
import { getPaste } from './pasteStore'
import { StreamError } from './streamClient'

export type PasteResolveErrorKind = 'missing' | 'unauthorized' | 'network' | 'corrupt'

export class PasteResolveError extends Error {
  kind: PasteResolveErrorKind
  constructor(kind: PasteResolveErrorKind, message: string) {
    super(message)
    this.name = 'PasteResolveError'
    this.kind = kind
  }
}

export interface ResolvedPaste {
  text: string
  source: 'local' | 'server'
}

const inflight = new Map<string, Promise<ResolvedPaste>>()

export function classifyResolveError(e: unknown): PasteResolveError {
  if (e instanceof PasteResolveError) return e
  if (e instanceof StreamError) {
    if (e.statusCode === 404) return new PasteResolveError('missing', 'Pasten findes ikke længere')
    if (e.category === 'auth' || e.category === 'forbidden' || e.statusCode === 401 || e.statusCode === 403) {
      return new PasteResolveError('unauthorized', 'Du har ikke adgang til denne tekst')
    }
  }
  return new PasteResolveError('network', 'Kunne ikke hente teksten')
}

export async function resolvePaste(o: {
  config?: ApiConfig
  store?: LocalPasteStore | null
  pasteId: string
  fetcher?: typeof getPaste
}): Promise<ResolvedPaste> {
  const { store, pasteId } = o
  if (store) {
    const local = await store.getByServerId(pasteId)
    if (local && typeof local.text === 'string' && local.text.length > 0) {
      return { text: local.text, source: 'local' }
    }
  }
  if (!o.config) throw new PasteResolveError('network', 'Ingen forbindelse til serveren')
  const config = o.config
  // Coalescing must preserve the authorization boundary even before a local store
  // exists or while credentials change. This key is in-memory only, removed on
  // settlement, and must never be logged or persisted. JSON avoids delimiter collisions.
  const key = JSON.stringify([config.apiBaseUrl, config.authToken, store?.scope ?? '', pasteId])
  const running = inflight.get(key)
  if (running) return await running
  const fetcher = o.fetcher ?? getPaste
  const p = (async (): Promise<ResolvedPaste> => {
    try {
      const r = await fetcher(config, pasteId)
      if (typeof r?.text !== 'string' || r.text.length === 0) {
        throw new PasteResolveError('corrupt', 'Teksten er tom eller beskadiget')
      }
      return { text: r.text, source: 'server' }
    } catch (e) {
      throw classifyResolveError(e)
    }
  })().finally(() => { inflight.delete(key) })
  inflight.set(key, p)
  return await p
}
