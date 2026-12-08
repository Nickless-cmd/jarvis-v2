/**
 * Local-first paste-lager (IndexedDB) — delspor A i `2026-12-04-desk-conversation-ui-design.md`.
 *
 * Problemet: en stor paste lå kun i Composerens React-state (`pendingPastes`) indtil
 * afsendelse. En reload, et nedbrud eller et netværksbrud mistede den, og afsendelsen
 * ventede på et POST. Her gemmes teksten lokalt STRAKS og varigt (hvor politikken tillader
 * det), og UI'et behøver aldrig vente på serveren for at vise, redigere eller beholde den.
 *
 * Hvad dette modul IKKE er: serverreferencen er stadig den kanoniske beskedværdi. Lageret er
 * en lokal cache + en kladde; `pasteResolution.ts` og `pasteSync.ts` bygger oven på det.
 *
 * Identitet: hver paste er en INSTANS (`localId`, tilfældigt), så to ens pastes i samme
 * besked bevarer rækkefølge og antal. `contentHash` (sha256 af scope + tekst) er den
 * idempotente identitet, som synkroniseringen deduplikerer på. Serverens id kan klienten
 * ikke regne ud (for medlemmer indgår en server-side nøgle), så `serverId` er en mapping,
 * der først findes når serveren har svaret.
 *
 * Scope: `scope` er en uigennemsigtig streng (server-origin + kanonisk bruger-id). Enhver
 * læsning og skrivning filtrerer på den, så én konto aldrig ser en andens paste. Tomt scope
 * fejler LUKKET: der skrives aldrig til IndexedDB.
 *
 * Ærlighed om varighed: `put()` svarer med `durable`. Er IndexedDB utilgængelig, er politikken
 * `persist=false` (medlem på web — samme regel som kladde-tekst, `persistPrivateText`), eller
 * fejler skrivningen (kvote), bevares teksten i HUKOMMELSEN, `durable=false` returneres, og en
 * hændelse udsendes. Modulet påstår aldrig varig lagring det ikke har. Hændelser indeholder
 * ALDRIG pastens tekst.
 */

export type PasteSyncState = 'local' | 'syncing' | 'synced' | 'failed'
export type StorageMode = 'persistent' | 'memory'

export interface LocalPaste {
  localId: string
  scope: string
  /** Hvilken Composer-kladde pastet hører til (fx `chat:<session>`); null efter afsendelse. */
  draftKey: string | null
  text: string
  lineCount: number
  charCount: number
  contentHash: string
  state: PasteSyncState
  serverId: string | null
  reference: string | null
  attempts: number
  lastError: string | null
  createdAt: number
  updatedAt: number
  /** Monotont løbenummer; sorteringsnøgle for rækkefølgen i en kladde. */
  seq: number
  sentAt: number | null
}

export type LocalPasteEvent =
  | { type: 'storage-unavailable'; reason: 'no-idb' | 'policy' | 'no-scope' }
  | { type: 'storage-error'; code: string }
  | { type: 'state'; localId: string; state: PasteSyncState }
  | { type: 'removed'; localId: string }
  | { type: 'cleanup'; removed: number }

export interface PutResult {
  paste: LocalPaste
  durable: boolean
  storageError?: string
}

export interface LocalPasteStore {
  readonly scope: string
  mode(): StorageMode
  /** `localId` kan forudgenereres (`newLocalId`), så UI'et kan vise chippen STRAKS og vente på put. */
  put(text: string, opts?: { draftKey?: string | null; localId?: string }): Promise<PutResult>
  /** Findes teksten kun i hukommelsen (varig skrivning forbudt/mislykket)? */
  isMemoryOnly(localId: string): boolean
  get(localId: string): Promise<LocalPaste | null>
  getByServerId(serverId: string): Promise<LocalPaste | null>
  list(): Promise<LocalPaste[]>
  listDraft(draftKey: string): Promise<LocalPaste[]>
  markSyncing(localId: string): Promise<LocalPaste | null>
  markSynced(localId: string, r: { serverId: string; reference: string }): Promise<LocalPaste | null>
  markFailed(localId: string, error: string): Promise<LocalPaste | null>
  /** Afsendt i en besked: ud af kladden, men bevaret som lokal cache. */
  markSent(localId: string): Promise<LocalPaste | null>
  touch(localId: string): Promise<LocalPaste | null>
  /** Brugeren trykker «prøv igen»: failed → local, forsøgstælleren nulstilles. */
  resetForRetry(localId: string): Promise<LocalPaste | null>
  remove(localId: string): Promise<void>
  /** «syncing» uden aktiv sync (processen døde) → «failed», så den kan prøves igen. */
  resumeInterrupted(opts?: { olderThanMs?: number }): Promise<LocalPaste[]>
  cleanup(opts?: { maxAgeMs?: number; maxBytes?: number }): Promise<{ removed: number }>
  clearScope(): Promise<void>
  onEvent(handler: (e: LocalPasteEvent) => void): () => void
}

export interface CreateOptions {
  scope: string
  /** false = politikken forbyder varig lagring (medlem på web): kun hukommelse. */
  persist: boolean
  /** undefined = global indexedDB; null = udtrykkeligt utilgængelig. */
  idb?: IDBFactory | null
  now?: () => number
  dbName?: string
}

const DB_NAME = 'jarvis-desk-paste'
const STORE = 'pastes'
const DAY_MS = 86_400_000
export const SYNCED_RETENTION_MS = 14 * DAY_MS
export const SYNCED_MAX_BYTES = 20 * 1024 * 1024

// ── hjælpere ────────────────────────────────────────────────────────────────

function lineCountOf(text: string): number {
  if (!text) return 0
  const stripped = text.endsWith('\n') ? text.slice(0, -1) : text
  return stripped.split('\n').length
}

/** cyrb53 ×2: deterministisk, ikke-kryptografisk — kun reserve hvor SubtleCrypto mangler. */
function fallbackHash(s: string): string {
  const h = (seed: number) => {
    let h1 = 0xdeadbeef ^ seed
    let h2 = 0x41c6ce57 ^ seed
    for (let i = 0; i < s.length; i++) {
      const ch = s.charCodeAt(i)
      h1 = Math.imul(h1 ^ ch, 2654435761)
      h2 = Math.imul(h2 ^ ch, 1597334677)
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909)
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909)
    return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16).padStart(14, '0')
  }
  return h(0) + h(1)
}

/** sha256 hex af `scope\0tekst` (SubtleCrypto), ellers en deterministisk reserve-hash. */
export async function contentHashFor(scope: string, text: string): Promise<string> {
  const input = `${scope}\u0000${text}`
  try {
    const subtle = globalThis.crypto?.subtle
    if (subtle) {
      const buf = await subtle.digest('SHA-256', new TextEncoder().encode(input))
      return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('')
    }
  } catch {
    // faldt tilbage — se under
  }
  return fallbackHash(input)
}

export function newLocalId(): string {
  const c = globalThis.crypto
  if (c?.randomUUID) return `lp_${c.randomUUID()}`
  const bytes = new Uint8Array(16)
  if (c?.getRandomValues) c.getRandomValues(bytes)
  else for (let i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256)
  return 'lp_' + Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

function errorCode(e: unknown): string {
  if (e && typeof e === 'object' && 'name' in e && typeof (e as { name: unknown }).name === 'string') {
    return (e as { name: string }).name
  }
  return 'UnknownError'
}

// ── IndexedDB ───────────────────────────────────────────────────────────────

const dbCache = new WeakMap<IDBFactory, Map<string, Promise<IDBDatabase>>>()

function openDb(factory: IDBFactory, name: string): Promise<IDBDatabase> {
  let perFactory = dbCache.get(factory)
  if (!perFactory) {
    perFactory = new Map()
    dbCache.set(factory, perFactory)
  }
  const cached = perFactory.get(name)
  if (cached) return cached
  const map = perFactory
  const p = new Promise<IDBDatabase>((resolve, reject) => {
    const req = factory.open(name, 1)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE)) {
        const os = db.createObjectStore(STORE, { keyPath: 'localId' })
        os.createIndex('byScope', 'scope', { unique: false })
        os.createIndex('byServer', ['scope', 'serverId'], { unique: false })
      }
    }
    req.onsuccess = () => {
      const db = req.result
      db.onversionchange = () => { db.close(); map.delete(name) }
      db.onclose = () => { map.delete(name) }
      resolve(db)
    }
    req.onerror = () => { map.delete(name); reject(req.error) }
    req.onblocked = () => { map.delete(name); reject(new Error('blocked')) }
  })
  map.set(name, p)
  p.catch(() => map.delete(name))
  return p
}

function reqToPromise<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    r.onsuccess = () => resolve(r.result)
    r.onerror = () => reject(r.error)
  })
}

function txDone(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
    tx.onabort = () => reject(tx.error ?? new Error('aborted'))
  })
}

/** Ryd ALT lokalt paste-indhold på tværs af scopes (fuld sletning / kontoskifte). */
export async function purgeAllLocalPastes(opts: { idb?: IDBFactory | null; dbName?: string } = {}): Promise<void> {
  const factory = opts.idb === undefined ? globalThis.indexedDB : opts.idb
  if (!factory) return
  try {
    const db = await openDb(factory, opts.dbName ?? DB_NAME)
    const tx = db.transaction(STORE, 'readwrite')
    tx.objectStore(STORE).clear()
    await txDone(tx)
  } catch {
    // Intet at rydde, eller lageret er utilgængeligt — begge dele er «ingen rester».
  }
}

// ── store ───────────────────────────────────────────────────────────────────

let lastSeq = 0

export function createLocalPasteStore(opts: CreateOptions): LocalPasteStore {
  const scope = opts.scope
  const now = opts.now ?? Date.now
  const dbName = opts.dbName ?? DB_NAME
  const factory: IDBFactory | null = opts.idb === undefined
    ? (typeof indexedDB !== 'undefined' ? indexedDB : null)
    : opts.idb
  const handlers = new Set<(e: LocalPasteEvent) => void>()
  /** Pastes hvis varige skrivning mislykkedes (eller aldrig var tilladt): lever kun her. */
  const memory = new Map<string, LocalPaste>()
  const activeSyncs = new Set<string>()
  let degraded = false

  const emit = (e: LocalPasteEvent) => {
    for (const h of handlers) {
      try { h(e) } catch { /* en lytter må ikke vælte lageret */ }
    }
  }

  const noScope = scope === ''
  const policyAllows = opts.persist && !noScope
  let unavailableReported = false
  const reportUnavailable = (reason: 'no-idb' | 'policy' | 'no-scope') => {
    if (unavailableReported) return
    unavailableReported = true
    emit({ type: 'storage-unavailable', reason })
  }

  const canUseIdb = (): boolean => {
    if (noScope) { reportUnavailable('no-scope'); return false }
    if (!opts.persist) { reportUnavailable('policy'); return false }
    if (!factory) { reportUnavailable('no-idb'); return false }
    return true
  }

  const db = (): Promise<IDBDatabase> => openDb(factory as IDBFactory, dbName)

  const mine = (r: LocalPaste | undefined | null): LocalPaste | null =>
    r && r.scope === scope ? r : null

  async function idbGet(localId: string): Promise<LocalPaste | null> {
    if (!canUseIdb()) return null
    try {
      const d = await db()
      return mine((await reqToPromise(d.transaction(STORE).objectStore(STORE).get(localId))) as LocalPaste | undefined)
    } catch (e) {
      emit({ type: 'storage-error', code: errorCode(e) })
      return null
    }
  }

  /** Skriv varigt hvis muligt. true = varigt gemt; false = bevaret i hukommelsen. */
  async function persist(rec: LocalPaste): Promise<{ durable: boolean; error?: string }> {
    if (!canUseIdb()) { memory.set(rec.localId, rec); return { durable: false } }
    try {
      const d = await db()
      const tx = d.transaction(STORE, 'readwrite')
      tx.objectStore(STORE).put(rec)
      await txDone(tx)
      memory.delete(rec.localId)
      degraded = false
      return { durable: true }
    } catch (e) {
      const code = errorCode(e)
      degraded = true
      memory.set(rec.localId, rec)
      emit({ type: 'storage-error', code })
      return { durable: false, error: code }
    }
  }

  async function load(localId: string): Promise<LocalPaste | null> {
    const m = memory.get(localId)
    if (m) return mine(m)
    return await idbGet(localId)
  }

  /** Atomisk læs-ændr-skriv. `fn` returnerer ny række, eller null for «ingen ændring». */
  async function update(localId: string, fn: (r: LocalPaste) => LocalPaste | null): Promise<LocalPaste | null> {
    const m = memory.get(localId)
    if (m || !canUseIdb()) {
      const cur = mine(m)
      if (!cur) return null
      const next = fn(cur)
      if (!next) return null
      memory.set(localId, next)
      return next
    }
    try {
      const d = await db()
      const tx = d.transaction(STORE, 'readwrite')
      const os = tx.objectStore(STORE)
      const cur = mine((await reqToPromise(os.get(localId))) as LocalPaste | undefined)
      if (!cur) { tx.abort(); return null }
      const next = fn(cur)
      if (!next) { tx.abort(); return null }
      os.put(next)
      await txDone(tx)
      return next
    } catch (e) {
      // Aborteret af os selv (ingen ændring) er ikke en lagerfejl.
      const code = errorCode(e)
      if (code === 'AbortError' || (e instanceof Error && e.message === 'aborted')) return null
      emit({ type: 'storage-error', code })
      return null
    }
  }

  async function allMine(): Promise<LocalPaste[]> {
    const out = new Map<string, LocalPaste>()
    if (canUseIdb()) {
      try {
        const d = await db()
        const rows = (await reqToPromise(
          d.transaction(STORE).objectStore(STORE).index('byScope').getAll(scope),
        )) as LocalPaste[]
        for (const r of rows) out.set(r.localId, r)
      } catch (e) {
        emit({ type: 'storage-error', code: errorCode(e) })
      }
    }
    for (const r of memory.values()) if (r.scope === scope) out.set(r.localId, r)
    return [...out.values()].sort((a, b) => a.seq - b.seq)
  }

  const setState = (localId: string, state: PasteSyncState) => emit({ type: 'state', localId, state })

  return {
    scope,

    mode(): StorageMode {
      return policyAllows && factory && !degraded ? 'persistent' : 'memory'
    },

    async put(text, o = {}) {
      const t = String(text ?? '')
      const stamp = now()
      // `seq` fastlægges SYNKRONT, før første await: samtidige put() skal ikke læse den
      // samme (senest tildelte) værdi bagefter — så blev rækkefølgen i en kladde tilfældig.
      lastSeq = Math.max(lastSeq + 1, stamp * 1000)
      const seq = lastSeq
      const rec: LocalPaste = {
        localId: o.localId ?? newLocalId(),
        scope,
        draftKey: o.draftKey ?? null,
        text: t,
        lineCount: lineCountOf(t),
        charCount: t.length,
        contentHash: await contentHashFor(scope, t),
        state: 'local',
        serverId: null,
        reference: null,
        attempts: 0,
        lastError: null,
        createdAt: stamp,
        updatedAt: stamp,
        seq,
        sentAt: null,
      }
      const r = await persist(rec)
      setState(rec.localId, 'local')
      return { paste: rec, durable: r.durable, ...(r.error ? { storageError: r.error } : {}) }
    },

    get: (localId) => load(localId),

    isMemoryOnly: (localId) => memory.has(localId),

    async getByServerId(serverId) {
      for (const r of memory.values()) if (r.scope === scope && r.serverId === serverId) return r
      if (!canUseIdb()) return null
      try {
        const d = await db()
        const r = (await reqToPromise(
          d.transaction(STORE).objectStore(STORE).index('byServer').get([scope, serverId]),
        )) as LocalPaste | undefined
        return mine(r)
      } catch (e) {
        emit({ type: 'storage-error', code: errorCode(e) })
        return null
      }
    },

    list: allMine,

    async listDraft(draftKey) {
      return (await allMine()).filter((r) => r.draftKey === draftKey && r.sentAt === null)
    },

    async markSyncing(localId) {
      const r = await update(localId, (cur) => {
        if (cur.state !== 'local' && cur.state !== 'failed') return null // allerede i gang / færdig
        return { ...cur, state: 'syncing', attempts: cur.attempts + 1, updatedAt: now() }
      })
      if (r) { activeSyncs.add(localId); setState(localId, 'syncing') }
      return r
    },

    async markSynced(localId, res) {
      const r = await update(localId, (cur) => {
        if (cur.state !== 'syncing') return null // forældet resultat: ingen sync var i gang
        return { ...cur, state: 'synced', serverId: res.serverId, reference: res.reference, lastError: null, updatedAt: now() }
      })
      if (r) { activeSyncs.delete(localId); setState(localId, 'synced') }
      return r
    },

    async markFailed(localId, error) {
      const r = await update(localId, (cur) => {
        if (cur.state === 'synced') return null
        return { ...cur, state: 'failed', lastError: error.slice(0, 300), updatedAt: now() }
      })
      if (r) { activeSyncs.delete(localId); setState(localId, 'failed') }
      return r
    },

    markSent: (localId) => update(localId, (cur) => ({ ...cur, sentAt: now(), draftKey: null, updatedAt: now() })),

    touch: (localId) => update(localId, (cur) => ({ ...cur, updatedAt: now() })),

    resetForRetry: (localId) => update(localId, (cur) =>
      cur.state === 'failed' ? { ...cur, state: 'local', attempts: 0, lastError: null, updatedAt: now() } : null),

    async remove(localId) {
      const cur = await load(localId)
      if (!cur) return // andres (eller ukendt) række: aldrig røres
      memory.delete(localId)
      activeSyncs.delete(localId)
      if (canUseIdb()) {
        try {
          const d = await db()
          const tx = d.transaction(STORE, 'readwrite')
          tx.objectStore(STORE).delete(localId)
          await txDone(tx)
        } catch (e) {
          emit({ type: 'storage-error', code: errorCode(e) })
        }
      }
      emit({ type: 'removed', localId })
    },

    async resumeInterrupted(o = {}) {
      const olderThan = o.olderThanMs ?? 0
      const out: LocalPaste[] = []
      for (const r of await allMine()) {
        if (r.state !== 'syncing' || activeSyncs.has(r.localId)) continue
        if (now() - r.updatedAt < olderThan) continue
        const f = await update(r.localId, (cur) =>
          cur.state === 'syncing' ? { ...cur, state: 'failed', lastError: 'afbrudt (genstart)', updatedAt: now() } : null)
        if (f) out.push(f)
      }
      return out
    },

    async cleanup(o = {}) {
      const maxAge = o.maxAgeMs ?? SYNCED_RETENTION_MS
      const maxBytes = o.maxBytes ?? SYNCED_MAX_BYTES
      // Upload acknowledgement is not message delivery: a synced paste may still
      // be the only durable draft record. Evict only after markSent released it.
      // Pending drafts remain protected even when the cache exceeds its budget.
      const synced = (await allMine()).filter((r) =>
        r.state === 'synced' && r.sentAt !== null && r.draftKey === null)
      const drop = new Set<string>()
      const t = now()
      for (const r of synced) if (t - r.updatedAt > maxAge) drop.add(r.localId)
      let bytes = synced.filter((r) => !drop.has(r.localId)).reduce((n, r) => n + r.charCount, 0)
      for (const r of [...synced].sort((a, b) => a.updatedAt - b.updatedAt || a.seq - b.seq)) {
        if (bytes <= maxBytes) break
        if (drop.has(r.localId)) continue
        drop.add(r.localId)
        bytes -= r.charCount
      }
      for (const id of drop) await this.remove(id)
      emit({ type: 'cleanup', removed: drop.size })
      return { removed: drop.size }
    },

    async clearScope() {
      for (const r of await allMine()) await this.remove(r.localId)
    },

    onEvent(h) {
      handlers.add(h)
      return () => { handlers.delete(h) }
    },
  }
}
