/**
 * Composerens ventende store pastes — bag det varige, local-first lager.
 *
 * Før: `pendingPastes` var React-state med HELE teksten. En reload mistede dem, og afsendelsen
 * ventede på et POST pr. paste. Nu ligger teksten i `localPasteStore`; her holdes kun
 * METADATA (linjer, tegn, tilstand), så den fulde tekst aldrig dubleres i kladde-/UI-state.
 *
 * - `add()` viser chippen STRAKS (optimistisk, synkront) og gemmer lokalt bagefter.
 * - Efter en reload genskabes kladdens pastes med deres ÆGTE tilstand (`resumeInterrupted`
 *   gør en afbrudt sync til `failed`, så den kan prøves igen).
 * - Upload sker ved afsendelse (`syncAll`), ikke ved indsættelse: tekst man indsætter og så
 *   fortryder forlader ikke maskinen.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { newLocalId, type LocalPaste, type PasteSyncState } from '../lib/localPasteStore'
import { getLocalPasteStore } from '../lib/pasteScope'
import { pasteLineCount } from '../lib/pasteStore'
import { MAX_SYNC_ATTEMPTS, syncMany, type SyncDeps } from '../lib/pasteSync'
import type { ApiConfig } from '../lib/api'

export interface PendingPasteView {
  localId: string
  lineCount: number
  charCount: number
  state: PasteSyncState
  /** Ligger teksten varigt på denne maskine — eller kun i hukommelsen? Aldrig en falsk påstand. */
  durable: boolean
  error: string | null
  reference: string | null
  /** Alle automatiske forsøg er brugt; kun «prøv igen» åbner for flere. */
  exhausted: boolean
}

/** none: ingen · ready: alle uploadet · uploading: en sync kører · needs-upload: mangler upload. */
export type PasteSendState = 'none' | 'ready' | 'uploading' | 'needs-upload'

const STALE_SYNC_MS = 60_000

export function usePendingPastes(o: {
  config?: ApiConfig
  scope: string
  persist: boolean
  draftKey: string
  syncDeps?: Partial<Pick<SyncDeps, 'post' | 'online' | 'sleep' | 'backoffMs' | 'maxAttempts'>>
}) {
  const { config, scope, persist, draftKey } = o
  const store = useMemo(() => (scope ? getLocalPasteStore(scope, persist) : null), [scope, persist])
  const [items, setItems] = useState<PendingPasteView[]>([])
  /** Chips der er vist, men hvis put() endnu ikke er færdig. */
  const optimistic = useRef(new Map<string, PendingPasteView>())
  const puts = useRef(new Map<string, Promise<unknown>>())
  const depsRef = useRef(o.syncDeps)
  depsRef.current = o.syncDeps
  const configRef = useRef(config)
  configRef.current = config

  const view = useCallback((p: LocalPaste): PendingPasteView => ({
    localId: p.localId,
    lineCount: p.lineCount,
    charCount: p.charCount,
    state: p.state,
    durable: !!store && store.mode() === 'persistent' && !store.isMemoryOnly(p.localId),
    error: p.lastError,
    reference: p.reference,
    exhausted: p.state === 'failed' && p.attempts >= (depsRef.current?.maxAttempts ?? MAX_SYNC_ATTEMPTS),
  }), [store])

  const refresh = useCallback(async () => {
    if (!store) { setItems([]); return }
    const list = (await store.listDraft(draftKey)).map(view)
    const seen = new Set(list.map((v) => v.localId))
    setItems([...list, ...[...optimistic.current.values()].filter((v) => !seen.has(v.localId))])
  }, [store, draftKey, view])

  // Genskab kladdens pastes (reload / samtaleskift) og hold visningen i takt med lageret.
  useEffect(() => {
    if (!store) { setItems([]); return }
    let alive = true
    void (async () => {
      await store.resumeInterrupted({ olderThanMs: STALE_SYNC_MS })
      if (alive) await refresh()
    })()
    const off = store.onEvent((e) => { if (alive && (e.type === 'state' || e.type === 'removed')) void refresh() })
    return () => { alive = false; off() }
  }, [store, refresh])

  /** false = der er intet lager (ingen identitet endnu): kalderen lader teksten stå inline. */
  const add = useCallback((text: string): boolean => {
    if (!store) return false
    const localId = newLocalId()
    const v: PendingPasteView = {
      localId, lineCount: pasteLineCount(text), charCount: text.length, state: 'local',
      durable: store.mode() === 'persistent', error: null, reference: null, exhausted: false,
    }
    optimistic.current.set(localId, v)
    setItems((prev) => [...prev, v])
    const p = store.put(text, { draftKey, localId })
      .catch(() => undefined)
      .finally(() => { optimistic.current.delete(localId); puts.current.delete(localId); void refresh() })
    puts.current.set(localId, p)
    return true
  }, [store, draftKey, refresh])

  const remove = useCallback(async (localId: string) => {
    optimistic.current.delete(localId)
    setItems((prev) => prev.filter((i) => i.localId !== localId))
    await puts.current.get(localId)
    await store?.remove(localId)
    await refresh()
  }, [store, refresh])

  /**
   * Upload alt der mangler. `ok` = alle har nu en serverreference. `busy` = en anden sync holder
   * (en parallel fane, eller et dobbelt tryk på send) — det er IKKE en fejl, og kalderen bliver
   * i ventetilstand. Samtidige kald i denne fane deler ÉT løb (ingen dobbelt-upload).
   */
  const running = useRef<Promise<{ ok: boolean; busy: boolean }> | null>(null)
  const syncAll = useCallback((): Promise<{ ok: boolean; busy: boolean }> => {
    if (running.current) return running.current
    const run = (async () => {
      const cfg = configRef.current
      if (!store || !cfg) return { ok: false, busy: false }
      await Promise.all([...puts.current.values()])
      const todo = (await store.listDraft(draftKey)).filter((p) => p.state !== 'synced')
      if (todo.length === 0) { await refresh(); return { ok: true, busy: false } }
      const res = await syncMany({ config: cfg, store, pastes: todo, ...(depsRef.current ?? {}) })
      await refresh()
      const outcomes = [...res.values()]
      const ok = outcomes.every((r) => r.status === 'synced')
      const busy = !ok && outcomes.every((r) => r.status === 'synced' || r.status === 'busy')
      return { ok, busy }
    })().finally(() => { running.current = null })
    running.current = run
    return run
  }, [store, draftKey, refresh])

  /** «Prøv igen»: nulstil de fejlede og upload på ny. */
  const retry = useCallback(async () => {
    if (!store) return { ok: false, busy: false }
    for (const p of await store.listDraft(draftKey)) if (p.state === 'failed') await store.resetForRetry(p.localId)
    return await syncAll()
  }, [store, draftKey, syncAll])

  /** Beskeden er afsendt: ud af kladden, men bevaret lokalt som cache (kan vises uden netværk). */
  const markSent = useCallback(async () => {
    if (!store) return
    await Promise.all([...puts.current.values()])
    for (const i of items) await store.markSent(i.localId)
    await refresh()
  }, [store, items, refresh])

  const sendState: PasteSendState = useMemo(() => {
    if (items.length === 0) return 'none'
    if (items.some((i) => i.state === 'syncing')) return 'uploading'
    if (items.every((i) => i.state === 'synced' && i.reference)) return 'ready'
    return 'needs-upload'
  }, [items])

  return {
    /** false: intet lager (endnu) — store pastes forbliver inline, som før. */
    available: store !== null,
    items,
    add,
    remove,
    syncAll,
    retry,
    markSent,
    sendState,
    /** Serverreferencerne i den rækkefølge pastes blev indsat — kun gyldig når `sendState==='ready'`. */
    references: useMemo(() => items.map((i) => i.reference ?? ''), [items]),
    /** Brugerens tekst findes kun i hukommelsen (politik/kvote) — UI'et skal sige det. */
    anyMemoryOnly: items.some((i) => !i.durable),
  }
}
