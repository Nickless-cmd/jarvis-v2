/**
 * Synkronisering af en lokal paste til serveren (`POST /paste`).
 *
 * Før: `doSend` ventede på et POST pr. paste og faldt STILLE tilbage til at sende hele
 * teksten inline, hvis det fejlede — også for en kæmpe paste. Nu:
 *  - upload sker ved afsendelse (brugerens eksplicitte hensigt), ikke ved indsættelse,
 *  - en fejl efterlader pasten lokalt (`failed`) og beskeden usendt, aldrig en inline-væg,
 *  - genforsøg er afgrænsede og eksplicitte. `apiFetch` gentager bevidst ikke et POST, men
 *    `POST /paste` ER idempotent (serverens id er en hash af teksten), så det er sikkert HER.
 *
 * Stale-vagt: bliver pastet fjernet midt i et kald (bruger trykker «fjern», logout), er
 * `markSynced` en no-op og udfaldet er `gone` — en slettet paste genopstår aldrig.
 */
import type { ApiConfig } from './api'
import type { LocalPaste, LocalPasteStore } from './localPasteStore'
import { parsePasteReference, savePaste } from './pasteStore'
import { StreamError } from './streamClient'

export const MAX_SYNC_ATTEMPTS = 5
export const DEFAULT_BACKOFF_MS = [500, 1500, 4000, 8000]

export type SyncOutcome =
  | { status: 'synced'; reference: string; serverId: string }
  | { status: 'failed'; error: string; retryable: boolean }
  | { status: 'busy' }
  | { status: 'gone' }

export interface SyncDeps {
  config: ApiConfig
  store: LocalPasteStore
  post?: typeof savePaste
  online?: () => boolean
  sleep?: (ms: number) => Promise<void>
  backoffMs?: number[]
  maxAttempts?: number
}

const realSleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

/** Fejlen forklaret til et menneske, og om et nyt forsøg kan hjælpe. Aldrig pastens tekst. */
export function classifySyncError(e: unknown): { message: string; retryable: boolean } {
  if (e instanceof StreamError) {
    if (e.category === 'auth') return { message: 'Login udløbet — log ind igen', retryable: false }
    if (e.category === 'forbidden') return { message: 'Serveren afviste uploaden', retryable: false }
    if (e.statusCode === 413) return { message: 'Teksten er for stor til serveren', retryable: false }
    if (e.statusCode !== null && e.statusCode >= 400 && e.statusCode < 500 && e.statusCode !== 408 && e.statusCode !== 429) {
      return { message: `Serveren afviste uploaden (HTTP ${e.statusCode})`, retryable: false }
    }
    return { message: e.statusCode ? `Upload fejlede (HTTP ${e.statusCode})` : 'Ingen forbindelse', retryable: e.retryable !== false }
  }
  return { message: 'Ingen forbindelse', retryable: true }
}

export async function syncPaste(deps: SyncDeps & { localId: string }): Promise<SyncOutcome> {
  const { store, localId, config } = deps
  const post = deps.post ?? savePaste
  const online = deps.online ?? (() => (typeof navigator === 'undefined' ? true : navigator.onLine !== false))
  const sleep = deps.sleep ?? realSleep
  const backoff = deps.backoffMs ?? DEFAULT_BACKOFF_MS
  const maxAttempts = deps.maxAttempts ?? MAX_SYNC_ATTEMPTS

  for (;;) {
    const cur = await store.get(localId)
    if (!cur) return { status: 'gone' }
    if (cur.state === 'synced' && cur.reference && cur.serverId) {
      return { status: 'synced', reference: cur.reference, serverId: cur.serverId }
    }
    if (cur.attempts >= maxAttempts && cur.state === 'failed') {
      return { status: 'failed', error: cur.lastError ?? 'Upload fejlede', retryable: false }
    }
    if (!online()) {
      // Intet kald: det ville fejle og tælle et forsøg. Pasten er stadig lokal og intakt.
      await store.markFailed(localId, 'Offline')
      return { status: 'failed', error: 'Offline', retryable: true }
    }
    const syncing = await store.markSyncing(localId)
    if (!syncing) return { status: 'busy' } // en anden sync holder den (eller den er færdig)

    try {
      const r = await post(config, syncing.text)
      if (!parsePasteReference(r.reference)) {
        await store.markFailed(localId, 'Ugyldigt svar fra serveren')
        return { status: 'failed', error: 'Ugyldigt svar fra serveren', retryable: false }
      }
      const done = await store.markSynced(localId, { serverId: r.pasteId, reference: r.reference })
      if (!done) return { status: 'gone' }
      return { status: 'synced', reference: r.reference, serverId: r.pasteId }
    } catch (e) {
      const { message, retryable } = classifySyncError(e)
      const failed = await store.markFailed(localId, message)
      if (!failed) return { status: 'gone' }
      if (!retryable || failed.attempts >= maxAttempts) {
        return { status: 'failed', error: message, retryable: false }
      }
      await sleep(backoff[Math.min(failed.attempts - 1, backoff.length - 1)] ?? 1000)
    }
  }
}

/**
 * Synkronisér flere pastes. Ens indhold (samme `contentHash`) uploades ÉN gang; de øvrige
 * instanser får det samme svar — serveren deduplikerer alligevel, men vi sparer kaldet.
 * Rækkefølgen af resultaterne følger rækkefølgen af `pastes`.
 */
export async function syncMany(deps: SyncDeps & { pastes: LocalPaste[] }): Promise<Map<string, SyncOutcome>> {
  const out = new Map<string, SyncOutcome>()
  const firstByHash = new Map<string, LocalPaste>()
  const followers: LocalPaste[] = []
  for (const p of deps.pastes) {
    if (firstByHash.has(p.contentHash)) followers.push(p)
    else firstByHash.set(p.contentHash, p)
  }
  await Promise.all([...firstByHash.values()].map(async (p) => {
    out.set(p.localId, await syncPaste({ ...deps, localId: p.localId }))
  }))
  for (const f of followers) {
    const lead = out.get(firstByHash.get(f.contentHash)!.localId)
    if (lead?.status === 'synced') {
      const s = await deps.store.markSyncing(f.localId)
      if (!s) {
        // Retry may include duplicates already confirmed by an earlier send attempt.
        // Read current durable state instead of treating every refused lease as busy.
        const current = await deps.store.get(f.localId)
        out.set(f.localId, !current ? { status: 'gone' }
          : current.state === 'synced' && current.reference && current.serverId
            ? { status: 'synced', reference: current.reference, serverId: current.serverId }
            : { status: 'busy' })
        continue
      }
      const done = await deps.store.markSynced(f.localId, { serverId: lead.serverId, reference: lead.reference })
      out.set(f.localId, done ? lead : { status: 'gone' })
    } else {
      out.set(f.localId, lead ?? { status: 'busy' })
    }
  }
  return out
}
