/** Delt læse-lag: kollapser dublerede GET-polls på tværs af komponenter.
 *
 *  Rod (Bjørn 17. aug 2026): desk'en pollede backenden 536 req/min fra ÉN klient, fordi
 *  flere komponenter uafhængigt spurgte om det SAMME — /chat/active-runs fra 4 komponenter
 *  (Sidebar/TakeoverHost/ChatView/CodeView), /central/realtime fra 3, /central/costs-daily
 *  ad 2 veje. Stormen sultede desk'ens egen SSE-læser → forbindelsen døde → Starlette
 *  cancellerede server-tasken → `CancelledError` → HELE Jarvis' run blev kasseret midt-flugt
 *  (vis_len=0). Se reference_cutoff_rootcause_pollstorm.
 *
 *  To mekanismer:
 *   1. **In-flight dedup + mikro-cache** — N komponenter der spørger om samme nøgle indenfor
 *      TTL deler ÉT svar. Ingen komponent skal ændre sit interval.
 *   2. **Streaming-backoff** — mens et run streamer forlænges TTL kraftigt, så baggrundsstøj
 *      ikke konkurrerer med SSE-læseren netop når det gør mest skade.
 *
 *  Fejl caches ALDRIG (en enkelt netværksfejl må ikke fastfryse en død værdi i TTL-vinduet).
 */

import { LOFT_MS, roFaktor, synligtLoft } from './ro'

interface CacheEntry {
  value: unknown
  at: number
}

const _cache = new Map<string, CacheEntry>()
const _inflight = new Map<string, Promise<unknown>>()
const _scope = new Map<string, string | null>()
let _streamActive = false

export interface SharedReadOptions {
  /** Hvor længe et svar må genbruges under normal drift. */
  ttlMs: number
  /** Optional login boundary. Never include a credential in the cache key. */
  scope?: string | null
  maxAgeMs?: number
  /** Hvor længe det må genbruges mens et run streamer (typisk meget længere). */
  streamingTtlMs?: number
  /** Loft for hvile-forlængelsen mens vinduet er SYNLIGT — se `RoValg.loftSynligMs`. */
  loftSynligMs?: number
}

/** Marker om et visible-run streamer lige nu (sættes fra StreamContext). */
export function setStreamActive(active: boolean): void {
  _streamActive = active
}

export function isStreamActive(): boolean {
  return _streamActive
}

function effectiveTtl(opts: SharedReadOptions): number {
  if (_streamActive && typeof opts.streamingTtlMs === 'number') {
    return Math.max(opts.ttlMs, opts.streamingTtlMs)
  }
  // Ingen kigger → længere TTL, så komponenternes uændrede intervaller
  // rammer cachen i stedet for nettet (se ro.ts). 1x mens noget streamer.
  return Math.min(
    opts.ttlMs * roFaktor(_streamActive), LOFT_MS,
    // Et synligt, hvilende vindue må ikke få et 16 s gammelt «intet run» tilbage.
    synligtLoft({ loftSynligMs: opts.loftSynligMs }),
  )
}

/** Læs via delt cache + in-flight dedup. Samme `key` = samme svar indenfor TTL. */
export async function sharedRead<T>(
  key: string,
  fetcher: () => Promise<T>,
  opts: SharedReadOptions,
): Promise<T> {
  if (_scope.get(key) !== opts.scope) {
    _cache.delete(key)
    _inflight.delete(key)
    if (opts.scope === undefined) _scope.delete(key)
    else _scope.set(key, opts.scope)
  }
  const hit = _cache.get(key)
  if (hit && Date.now() - hit.at < Math.min(effectiveTtl(opts), opts.maxAgeMs ?? Infinity)) {
    return hit.value as T
  }

  const pending = _inflight.get(key)
  if (pending) return pending as Promise<T>

  // A response from a retired login cannot populate or evict its successor.
  const p = fetcher().then(value => {
    if (_inflight.get(key) === p) _cache.set(key, { value, at: Date.now() })
    return value
  }).finally(() => {
    if (_inflight.get(key) === p) _inflight.delete(key)
  })
  _inflight.set(key, p)
  return p
}

/** Drop responses, in-flight references and credential scopes at logout. */
export function clearSharedReads(): void {
  _scope.clear()
  _cache.clear()
  _inflight.clear()
}

export function __resetSharedRead(): void {
  clearSharedReads()
  _streamActive = false
}
