/** Central and Mind API functions. apiFetch is used only when a function is called. */
import type { ApiConfig } from './apiTypes'
import { apiFetch } from './api'
import { sharedRead } from './sharedRead'

// ─── Den Intelligente Central — real-time owner-vindue (code mode) ───────────
export interface CentralFeedItem {
  cluster: string; nerve: string; kind: string; decision: string
  reason: string; run_id: string; security: boolean
}
export interface CentralIncident {
  cluster: string; nerve: string; kind: string; severity: string; message: string; ts: string
}
export interface CentralClusterStatus {
  cluster: string; status: 'green' | 'yellow' | 'red' | 'idle'; security: boolean
}
export interface CentralAnomaly {
  signature: string; category: string; importance: string; source: string
  count: number; first_seen: string; last_seen: string; sample: string
}
export interface CentralSnapshot {
  status: 'green' | 'yellow' | 'red'
  coverage: { nerves?: number; clusters?: number; security_clusters?: number; trace_buffer?: number }
  diagnose: { decide_ok?: boolean; observe_ok?: boolean; degraded?: boolean }
  feed: CentralFeedItem[]
  incidents: CentralIncident[]
  open_breakers: string[]
  config_drift: { declared_port?: unknown; actual_port?: unknown } | null
  clusters?: CentralClusterStatus[]
  anomalies?: { counts?: Record<string, number>; recent?: CentralAnomaly[] }
  processes?: { process: string; degraded?: boolean; open_breakers?: string[] }[]
  learning: {
    degrading?: { target: string; rate_hr?: number }[]
    autonomy?: string
    autonomy_reason?: string
    proposals?: number
    root_causes?: { target: string; count: number }[]
  }
}

/** Snapshot af Centralens live-tilstand (owner-only; 403 for ikke-ejere).
 *  Delt læsning: CentralPanel, CentralHud og CentralBadge poller alle denne → 128 req/min.
 *  Kollapses til ét kald pr. TTL; kraftig backoff mens et run streamer. */
export async function getCentralRealtime(config: ApiConfig): Promise<CentralSnapshot> {
  return sharedRead(
    `central-realtime:${config.apiBaseUrl}`,
    () => apiFetch<CentralSnapshot>(config, '/central/realtime'),
    { ttlMs: 3_000, streamingTtlMs: 15_000 },
  )
}

/** Live owner-terminal ind i Centralen: kør en kommando-linje, få terminal-linjer retur. */
export async function runCentralCommand(
  config: ApiConfig, line: string,
): Promise<{ ok: boolean; command: string; lines: string[] }> {
  return apiFetch(config, '/central/command', { method: 'POST', body: { line } })
}

/** Fuldt diagnostik-data til Central-HUD'ens Diagnostik-mode (incidents/anomalier/silent-
 *  failures/rod-årsager). Owner-only. */
export interface CentralDiagnostics {
  incidents: { severity: string; kind: string; cluster: string; nerve: string; message: string; ts: string; run_id?: string }[]
  anomalies: { signature: string; importance: string; category: string; count: number; sample: string; last_seen: string; location?: string }[]
  instrument: { kind: string; severity: string; score: number; file: string; line: number; snippet: string }[]
  root_causes: { cluster: string; nerve: string; count: number }[]
  degrading: { cluster: string; nerve: string; recent_rate_hr?: number }[]
}
export async function getCentralDiagnostics(config: ApiConfig): Promise<CentralDiagnostics> {
  return apiFetch(config, '/central/diagnostics')
}

/** Provider-helbred til Central-HUD'en (læser gemt ping-snapshot — billigt). */
export interface CentralProvider { provider: string; ok: boolean; degraded: boolean; latency_ms: number; model_count: number }
export async function getCentralProviders(
  config: ApiConfig,
): Promise<{ providers: CentralProvider[]; dry_cheap: string[]; summary: string }> {
  return apiFetch(config, '/central/providers')
}

/** Jarvis Mind-hub (Centralen som ÉT samlingspunkt). Uden section → index af alle faner.
 *
 *  `tabs` bærer undertab-strukturen fra hub-indexet (tom for sektioner uden). Den
 *  kommer fra serveren i stedet for at være hardcodet her: ellers ville fane-træet
 *  bo to steder og kunne drive fra hinanden. */
export interface MindTabEntry { tab: string; label: string }
export interface MindIndexEntry {
  section: string
  label: string
  ready: boolean
  tabs?: MindTabEntry[]
}
export async function getMindIndex(config: ApiConfig): Promise<{ index: MindIndexEntry[] }> {
  return apiFetch(config, '/central/mind')
}
/** Én Jarvis Mind-sektions projektion (læst fra Centralens cachede kilde — ét ground truth).
 *  `tab` vælger en undertab (fx `mind` + `sjael`): hver gruppe er sin egen projektion, så
 *  payloaden bliver 2-36 KB i stedet for de 110 KB hele surfaces-dicten fylder. */
export async function getMindSection(
  config: ApiConfig, section: string, tab?: string,
): Promise<Record<string, unknown>> {
  const q = new URLSearchParams({ section })
  if (tab) q.set('tab', tab)
  return apiFetch(config, `/central/mind?${q.toString()}`)
}

export interface MatrixKarakterUdfald {
  outcome: string
  tekst: string
  tone: 'ok' | 'warn' | 'bad' | 'neutral' | 'ukendt'
}
export interface MatrixKarakter {
  name: string
  funktion: string
  priority: number
  cooldown_minutes: number
  effektiv_cooldown_minutes: number
  last_run_at: string | null
  udfald: MatrixKarakterUdfald | null
  udfald_at: string | null
}
export interface MatrixKarakterer {
  active: boolean
  tempo: number
  antal: number
  karakterer: MatrixKarakter[]
}
/** Matrix-karaktererne, filtreret ud af cadence-registret SERVER-SIDE (listen
 *  hardkodes aldrig her — se core/services/matrix_karakterer.py). */
export async function getMatrixKarakterer(config: ApiConfig): Promise<MatrixKarakterer> {
  return apiFetch(config, '/mc/matrix-karakterer')
}

const BESLUTNINGS_RUTER: Record<string, string> = {
  'initiative:approve': '/mc/initiatives/{id}/approve',
  'initiative:reject': '/mc/initiatives/{id}/reject',
  'life_project:endorse': '/mc/life-projects/{id}/endorse',
  'life_project:abandon': '/mc/life-projects/{id}/abandon',
}

/**
 * Svar på ét af Jarvis' egne forslag.
 *
 * Ruterne har eksisteret hele tiden; der var bare ingen knap, og 31 initiativer
 * udløb ubesvarede. Serveren svarer HTTP 200 med `ok: false` når id'et er væk
 * (typisk udløbet mens fanen stod åben) — derfor afgør `ok`, ikke status-koden.
 */
export async function actOnDecision(
  config: ApiConfig, kind: string, id: string, action: string,
): Promise<{ ok: boolean; error?: string }> {
  const skabelon = BESLUTNINGS_RUTER[`${kind}:${action}`]
  if (!skabelon) return { ok: false, error: `${action} findes ikke for ${kind}` }
  const raw = await apiFetch<{ ok?: unknown; error?: unknown }>(
    config, skabelon.replace('{id}', encodeURIComponent(id)), { method: 'POST' },
  )
  return { ok: raw.ok === true, error: typeof raw.error === 'string' ? raw.error : undefined }
}

export interface CentralNerveDetail {
  nerve: string; cluster: string; security: boolean; location: string
  enabled: boolean; recent: CentralFeedItem[]
}
export async function getCentralNerve(config: ApiConfig, nerve: string): Promise<CentralNerveDetail> {
  return apiFetch<CentralNerveDetail>(config, `/central/nerve/${encodeURIComponent(nerve)}`)
}
// ─── Continuity-v1 — kontinuitet mellem samtaler (owner-view, read-only) ─────
export interface KontinuitetKilde {
  source: string; last_good: string | null; age_s: number | null; enabled: boolean
}
export interface KontinuitetJob {
  last_tick_at: string; age_s: number; interval_s: number; stale: boolean; status: string
  added: number; error: string | null; ticks: number; pending: number; lost: number
  degraded: boolean; last_bus_id: number
}
export interface KontinuitetLevering {
  measured?: false; pending?: number; lost?: number; degraded?: boolean; stale?: boolean
}
export interface KontinuitetFlade {
  status: string               // ok | empty | refresh_pending | not_started | unavailable
  reason?: string
  revision?: number | null
  age_s?: number | null
  sources?: KontinuitetKilde[]
  coverage?: { gaps: number; open: number }
  episodes?: { open: number; closed: number; recent: { subject: string; opened_at: string; closed_at: string | null }[] }
  obligations?: { ref: string; execution: string | null; review: string | null }[]
  omitted?: { optional_groups: number }
  pending_delivery?: KontinuitetLevering
  runtime?: KontinuitetJob | { measured: false }
  sections?: { handoff: { on: boolean; reason: string } }
  local_response?: { available: boolean; reason: string }
  time?: { n: number; measured: boolean; largest?: string | null }
  ts?: string
}
export async function getKontinuitet(config: ApiConfig): Promise<KontinuitetFlade> {
  return apiFetch<KontinuitetFlade>(config, '/central/continuity-v1')
}

export async function toggleCentralNerve(config: ApiConfig, nerve: string, enabled: boolean): Promise<unknown> {
  return apiFetch(config, `/central/nerve/${encodeURIComponent(nerve)}/toggle?enabled=${enabled}`, { method: 'POST' })
}

