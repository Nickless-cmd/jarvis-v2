/**
 * Mermaid på mobilen — serveren tegner, telefonen viser et billede.
 *
 * Cache/in-flight er scopet til backend + verificeret konto + epoch.
 * Logout/konto/backend-skift aborterer ejet arbejde og gamle completions
 * kan hverken genbefolke cache eller slette en nyere entry. Transiente
 * fejl (401/429/503/offline/timeout) caches ikke permanent; kun
 * deterministisk ugyldig kilde negative-caches kort.
 */
import type { ApiConfig } from './types'
import { klientHoveder } from './apiClient'

export interface MermaidBillede {
  uri: string
  bredde: number
  hoejde: number
}

const POLICY = 'mermaid-p1-v1'
const MAX_CACHE_BYTES = 8 * 1024 * 1024
const MAX_CACHE_ENTRIES = 64
const MAX_INFLIGHT = 32
const SUCCESS_TTL_MS = 60 * 60 * 1000
const NEGATIVE_TTL_MS = 60 * 1000
const ABORT_MS = 25_000
const MAX_PNG_BYTES = 4_000_000

interface CacheEntry {
  billede: MermaidBillede | null
  bytes: number
  expires: number
}

interface Flight {
  promise: Promise<MermaidBillede | null>
  controller: AbortController
  epoch: number
}

const cache = new Map<string, CacheEntry>()
let cacheBytes = 0
const undervejs = new Map<string, Flight>()
let epoch = 0
let activeScope = ''

function hashText(value: string): string {
  // Kun in-memory scope-fingerprint når localUserId mangler; aldrig rå token
  // som nøgle og aldrig persisteret.
  let h1 = 0x811c9dc5
  let h2 = 0x01000193
  for (let i = 0; i < value.length; i++) {
    const c = value.charCodeAt(i)
    h1 = Math.imul(h1 ^ c, 0x01000193)
    h2 = Math.imul(h2 + c, 0x85ebca6b)
  }
  return `${(h1 >>> 0).toString(16)}-${(h2 >>> 0).toString(16)}-${value.length}`
}

function scopeFor(config: ApiConfig): string {
  let backend = config.apiBaseUrl
  try {
    backend = new URL(config.apiBaseUrl).origin
  } catch {
    // Behold rå værdi som scope; fetch vil fejle transient nedenfor.
  }
  const account = config.localUserId || `token:${hashText(config.authToken || '')}`
  return `${POLICY}\0${backend}\0${account}`
}

function keyFor(config: ApiConfig, code: string): string {
  return `${scopeFor(config)}\0${epoch}\0${hashText(code)}\0${code.length}`
}

function ensureScope(config: ApiConfig): void {
  const scope = scopeFor(config)
  if (!activeScope) {
    activeScope = scope
    return
  }
  if (scope !== activeScope) {
    _nulstilMermaidCache()
    activeScope = scope
  }
}

/**
 * Visnings-scope til komponentens tilstandsnøgle. Skal skifte, når
 * cachen nulstilles (logout/genlogin), også på samme konto/backend —
 * ellers overlever en fejlet tilstand (fx efter 503) genlogin, fordi
 * komponenten ser samme nøgle og aldrig henter igen. Skal også skifte
 * ved automatisk tokenfornyelse på samme konto: en 401-fejlet blok skal
 * hente igen med det nye token, mens et cachet billede stadig rammer
 * cache (cache-nøglen er konto-scopet, ikke token-scopet). Kun
 * fingerprint, aldrig rå token.
 */
export function mermaidViewScope(config: ApiConfig | null): string {
  return config ? `${scopeFor(config)}\0${epoch}\0${hashText(config.authToken || '')}` : ''
}

export function _nulstilMermaidCache(): void {
  epoch += 1
  activeScope = ''
  cache.clear()
  cacheBytes = 0
  for (const flight of undervejs.values()) flight.controller.abort()
  undervejs.clear()
}

function cacheGet(key: string): MermaidBillede | null | undefined {
  const entry = cache.get(key)
  if (!entry) return undefined
  if (entry.expires <= Date.now()) {
    cache.delete(key)
    cacheBytes -= entry.bytes
    return undefined
  }
  cache.delete(key)
  cache.set(key, entry)
  return entry.billede
}

function cachePut(key: string, billede: MermaidBillede | null, ttl: number): void {
  const bytes = billede ? billede.uri.length : 128
  if (bytes > MAX_CACHE_BYTES) return
  const old = cache.get(key)
  if (old) cacheBytes -= old.bytes
  cache.delete(key)
  cache.set(key, { billede, bytes, expires: Date.now() + ttl })
  cacheBytes += bytes
  while (cache.size > MAX_CACHE_ENTRIES || cacheBytes > MAX_CACHE_BYTES) {
    const first = cache.entries().next().value as [string, CacheEntry] | undefined
    if (!first) break
    cache.delete(first[0])
    cacheBytes -= first[1].bytes
  }
}

/**
 * Fjern præcis én defekt cachepost (native afkodningsfejl): kun hvis
 * posten stadig er det afviste billede for denne konto/kilde. En nyere
 * post for samme kilde må ikke slettes af en sen fejl fra et gammelt
 * billede. Uden dette genbruger genmontering de afviste bytes.
 */
export function fjernDefektMermaid(
  config: ApiConfig | null,
  code: string,
  billede: MermaidBillede,
): void {
  if (!config) return
  // Sen fejl fra konto A efter skift til B: afstå uden scopeskrift.
  // ensureScope her ville nulstille B's cache og afbryde B's hentning.
  if (activeScope && scopeFor(config) !== activeScope) return
  const key = keyFor(config, code)
  const entry = cache.get(key)
  if (entry?.billede === billede) {
    cache.delete(key)
    cacheBytes -= entry.bytes
  }
}

export function cachetMermaid(
  config: ApiConfig | null,
  code: string,
): MermaidBillede | null | undefined {
  if (!config) return undefined
  ensureScope(config)
  return cacheGet(keyFor(config, code))
}

function validPngBase64(value: unknown): value is string {
  if (typeof value !== 'string' || !value) return false
  if (value.length > Math.ceil(MAX_PNG_BYTES * 4 / 3) + 4) return false
  // PNG-signatur i base64 begynder altid med iVBORw0KGgo.
  return value.startsWith('iVBORw0KGgo') && /^[A-Za-z0-9+/]+={0,2}$/.test(value)
}

export function hentMermaid(
  config: ApiConfig,
  code: string,
  fetchFn: typeof fetch = fetch,
): Promise<MermaidBillede | null> {
  ensureScope(config)
  const key = keyFor(config, code)
  const ramt = cacheGet(key)
  if (ramt !== undefined) return Promise.resolve(ramt)
  // In-flight afgrænses pr. tokenversion: fornyes token, mens første
  // kald venter, må ny visning ikke genbruge det gamle kald (sen 401
  // ville ellers give ét kald i stedet for to). Færdig billedcache
  // forbliver konto-scopet via key.
  const flightKey = `${key}\0${hashText(config.authToken || '')}`
  const iGang = undervejs.get(flightKey)
  if (iGang) return iGang.promise
  if (undervejs.size >= MAX_INFLIGHT) return Promise.resolve(null)

  const controller = new AbortController()
  const flightEpoch = epoch
  const timer = setTimeout(() => controller.abort(), ABORT_MS)
  const flight: Flight = {
    promise: Promise.resolve(null),
    controller,
    epoch: flightEpoch,
  }
  // Registrér FØR start: et synkront transportkast når catch/finally,
  // før et await suspenderer — registreres først bagefter, bliver det
  // afsluttede job hængende i undervejs for evigt (singleflight-læk).
  undervejs.set(flightKey, flight)
  const promise = (async (): Promise<MermaidBillede | null> => {
    try {
      const url = new URL('/api/mermaid/render', config.apiBaseUrl).toString()
      const res = await fetchFn(url, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          ...klientHoveder(),
          Authorization: `Bearer ${config.authToken}`,
        },
        body: JSON.stringify({ kilde: code }),
        signal: controller.signal,
      })
      if (!res.ok) {
        // Kun deterministisk ugyldig kilde må negative-caches. 401/429/
        // 503/timeout/offline skal kunne lykkes efter recovery.
        if (res.status === 422 && flightEpoch === epoch) {
          cachePut(key, null, NEGATIVE_TTL_MS)
        }
        return null
      }
      const data = (await res.json()) as {
        png_base64?: unknown
        bredde?: unknown
        hoejde?: unknown
      }
      if (!validPngBase64(data.png_base64)) return null
      const bredde = typeof data.bredde === 'number' ? data.bredde : 0
      const hoejde = typeof data.hoejde === 'number' ? data.hoejde : 0
      if (!(bredde >= 1 && bredde <= 1400 && hoejde >= 1 && hoejde <= 1600)) {
        return null
      }
      const billede = {
        uri: `data:image/png;base64,${data.png_base64}`,
        bredde,
        hoejde,
      }
      if (flightEpoch === epoch) cachePut(key, billede, SUCCESS_TTL_MS)
      return billede
    } catch {
      return null
    } finally {
      clearTimeout(timer)
      const current = undervejs.get(flightKey)
      if (current === flight) undervejs.delete(flightKey)
    }
  })()
  flight.promise = promise
  return promise
}
