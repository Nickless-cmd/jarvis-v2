import { apiFetch, type ApiConfig } from './api'

export type RoutineStatus = 'draft' | 'active' | 'paused' | 'stopped' | 'archived' | 'deleted'
export type RoutineAccessScope = 'user_private' | 'system_owner'
export type RoutineTriggerKind = 'manual' | 'schedule' | 'interval' | 'event' | 'system'
export type RoutineCapabilityScope = 'chat' | 'code' | 'system'
export type RoutineBookingMode = 'chat' | 'code'
export type RoutineHomeChoice = 'CURRENT_SESSION' | 'NEW_DEDICATED_SESSION'
export type RoutineExecutionMode = 'session'

export interface RoutineBookingScope {
  owner_id?: string
  domain?: RoutineBookingMode
  session_id?: string
  workspace?: string
  workspace_kind?: string
  workspace_root?: string
}

export interface RoutineBooking {
  schema_version: 1
  scope: RoutineBookingScope
  origin_scope: RoutineBookingScope
  home_choice: RoutineHomeChoice
  authority_ref: string
  revision: number
  wake_allowed: boolean
  booked_role: string
  lineage: string
}

/** Rutinens viste titel: navnet når det er sat, ellers første meningsfulde
 *  linje af instruktionen med markdown-markører fjernet.
 *
 *  Oversigten skal kunne læses på én linje (Bjørn 4/12-2026). Instruktionen er
 *  en hel prompt, ikke en titel — den hører bag en udfoldning. Uden rensningen
 *  lækkede rå `##`-markører direkte ind i titlen.
 */
export function rutineTitel(r: { name?: string; instruction?: string }): string {
  const navn = (r.name ?? '').trim()
  if (navn) return rensTitel(navn)
  for (const linje of (r.instruction ?? '').split('\n')) {
    const renset = rensTitel(linje)
    if (renset) return renset
  }
  return 'Rutine'
}

function rensTitel(linje: string): string {
  return linje
    .replace(/^\s*#{1,6}\s*/, '')
    .replace(/^\s*[-*+]\s+/, '')
    .replace(/^\s*\d+[.)]\s+/, '')
    .replace(/^\s*>\s*/, '')
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
}

export interface Routine {
  routine_id: string
  owner_user_id: string
  canonical_owner_user_id?: string
  access_scope: RoutineAccessScope
  name: string
  instruction: string
  capability_scope: RoutineCapabilityScope
  trigger_kind: RoutineTriggerKind
  trigger_config: Record<string, unknown>
  permission_policy: Record<string, unknown>
  delivery_policy: Record<string, unknown>
  inbox_policy: Record<string, unknown>
  retention_policy: Record<string, unknown>
  failure_policy: Record<string, unknown>
  jarvis_restart_allowed: boolean
  status: RoutineStatus
  version: number
  created_at: string
  updated_at: string
  stopped_at?: string | null
  archived_at?: string | null
  home?: RoutineBookingScope
}

export interface RoutineRun {
  run_id: string
  routine_id: string
  owner_user_id?: string
  access_scope?: RoutineAccessScope
  routine_version?: number
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelling' | 'cancelled' | 'skipped'
  created_at: string
  /** Det samlede svar, dekrypteret af serveren. Findes kun på GET /runs/{id}. */
  result?: string | null
  diagnostic_code?: string | null
  started_at?: string | null
  finished_at?: string | null
}

export interface RoutineEvent {
  event_id: string
  run_id?: string
  seq?: number
  kind: string
  payload?: Record<string, unknown>
  terminal?: number | boolean
  created_at: string
  [key: string]: unknown
}

export interface RoutineDraft {
  name: string
  instruction: string
  capability_scope: RoutineCapabilityScope
  trigger_kind: RoutineTriggerKind
  trigger_config?: Record<string, unknown>
  permission_policy?: Record<string, unknown>
  delivery_policy?: Record<string, unknown>
  inbox_policy?: Record<string, unknown>
  retention_policy?: Record<string, unknown>
  failure_policy?: Record<string, unknown>
  access_scope?: RoutineAccessScope
  jarvis_restart_allowed?: boolean
}

export interface RoutineBookingCreate {
  name: string
  instruction: string
  capability_scope: RoutineBookingMode
  trigger_kind: Exclude<RoutineTriggerKind, 'system'>
  home_choice: RoutineHomeChoice
  booking_key: string
  origin_session_id: string
  wake_allowed: boolean
  execution_mode?: RoutineExecutionMode
  trigger_config?: Record<string, unknown>
  permission_policy?: Record<string, unknown>
  inbox_policy?: Record<string, unknown>
  retention_policy?: Record<string, unknown>
  failure_policy?: Record<string, unknown>
  jarvis_restart_allowed?: boolean
}

export type RoutinePatch = Partial<RoutineDraft>
export type RoutineAction = 'pause' | 'resume' | 'stop' | 'restart' | 'archive' | 'restore'

const BOOKING_KEY_RE = /^[A-Za-z0-9._:-]{1,128}$/
const HOME_CHOICES = new Set<string>(['CURRENT_SESSION', 'NEW_DEDICATED_SESSION'])
const BOOKING_MODES = new Set<string>(['chat', 'code'])
const BOOKING_COMMAND_KEYS = new Set(['home_choice', 'booking_key', 'origin_session_id', 'wake_allowed', 'execution_mode'])
const CLIENT_AUTHORITY_KEYS = new Set(['owner_user_id', 'canonical_owner_user_id', 'workspace_name', 'workspace_kind', 'workspace_root'])

export const listRoutines = (config: ApiConfig) =>
  apiFetch<Routine[]>(config, '/api/routines')

export async function createRoutine(config: ApiConfig, draft: RoutineBookingCreate): Promise<Routine> {
  if (!BOOKING_MODES.has(draft.capability_scope)) {
    throw new Error('Rutinebooking kræver Chat eller Code som arbejdsområde.')
  }
  if ((draft.trigger_kind as string) === 'system') {
    throw new Error('System-udløser kan ikke bruges til brugerbooking.')
  }
  if (!HOME_CHOICES.has(draft.home_choice)) {
    throw new Error('Vælg om rutinen skal bo i denne eller en ny dedikeret samtale.')
  }
  if (typeof draft.booking_key !== 'string' || !BOOKING_KEY_RE.test(draft.booking_key)) {
    throw new Error('En gyldig booking_key er påkrævet.')
  }
  const originId = typeof draft.origin_session_id === 'string' ? draft.origin_session_id.trim() : ''
  if (!originId || originId.startsWith('auto-')) {
    throw new Error('En aktiv Chat- eller Code-samtale er påkrævet ved booking.')
  }
  if (typeof draft.wake_allowed !== 'boolean') {
    throw new Error('wake_allowed skal vælges eksplicit.')
  }
  if (draft.execution_mode !== undefined && draft.execution_mode !== 'session') {
    throw new Error('Brugerbookede rutiner kræver session-udførelse.')
  }
  const body: Record<string, unknown> = {
    name: draft.name,
    instruction: draft.instruction,
    capability_scope: draft.capability_scope,
    trigger_kind: draft.trigger_kind,
    execution_mode: 'session',
    home_choice: draft.home_choice,
    booking_key: draft.booking_key,
    origin_session_id: originId,
    wake_allowed: draft.wake_allowed,
  }
  if (draft.trigger_config !== undefined) body.trigger_config = draft.trigger_config
  if (draft.permission_policy !== undefined) body.permission_policy = draft.permission_policy
  if (draft.inbox_policy !== undefined) body.inbox_policy = draft.inbox_policy
  if (draft.retention_policy !== undefined) body.retention_policy = draft.retention_policy
  if (draft.failure_policy !== undefined) body.failure_policy = draft.failure_policy
  if (draft.jarvis_restart_allowed !== undefined) body.jarvis_restart_allowed = draft.jarvis_restart_allowed
  return apiFetch<Routine>(config, '/api/routines', { method: 'POST', body })
}

export const updateRoutine = (config: ApiConfig, routineId: string, expectedVersion: number, patch: RoutinePatch) => {
  const clean: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(patch)) {
    if (v === undefined || BOOKING_COMMAND_KEYS.has(k) || CLIENT_AUTHORITY_KEYS.has(k)) continue
    if (k === 'delivery_policy' && v && typeof v === 'object') {
      const { booking: _drop, ...rest } = v as Record<string, unknown>
      clean[k] = rest
      continue
    }
    clean[k] = v
  }
  return apiFetch<Routine>(config, `/api/routines/${encodeURIComponent(routineId)}`, {
    method: 'PATCH', body: { expected_version: expectedVersion, ...clean },
  })
}

export const deleteRoutine = (config: ApiConfig, routineId: string) =>
  apiFetch<{ deleted: boolean }>(config, `/api/routines/${encodeURIComponent(routineId)}`, { method: 'DELETE' })

export const routineAction = (config: ApiConfig, routineId: string, action: RoutineAction) =>
  apiFetch<Routine>(config, `/api/routines/${encodeURIComponent(routineId)}/actions/${action}`, { method: 'POST' })

export const runRoutine = (config: ApiConfig, routineId: string) =>
  apiFetch<RoutineRun>(config, `/api/routines/${encodeURIComponent(routineId)}/runs`, { method: 'POST', body: {} })

export const listRoutineRuns = (config: ApiConfig, routineId: string) =>
  apiFetch<RoutineRun[]>(config, `/api/routines/${encodeURIComponent(routineId)}/runs`)

/**
 * Ét run MED resultatet. `listRoutineRuns` læser `list_runs` i db-laget, som
 * ikke dekrypterer — så listen bærer aldrig `result`. Kun dette kald giver
 * det svar rutinen faktisk leverede.
 */
export const getRoutineRun = (config: ApiConfig, runId: string) =>
  apiFetch<RoutineRun>(config, `/api/routines/runs/${encodeURIComponent(runId)}`)

export const listRoutineEvents = (config: ApiConfig, runId: string) =>
  apiFetch<RoutineEvent[]>(config, `/api/routines/runs/${encodeURIComponent(runId)}/events`)

export const cancelRoutineRun = (config: ApiConfig, runId: string) =>
  apiFetch<RoutineRun>(config, `/api/routines/runs/${encodeURIComponent(runId)}/cancel`, { method: 'POST' })

/** En system-rutines arbejde ligger i autonome sessioner, ikke i `routine_runs`.
 *  «System · heartbeat» har nul kørsler men 672 beskeder i `auto-heartbeat-…`.
 *  Uden dette opslag står dens Kørsler-fane tom (målt 15/11-2026). */
export const listOriginSessions = (config: ApiConfig, routineId: string) =>
  apiFetch<{ session_id: string; title: string; updated_at: string }[]>(
    config,
    `/api/routines/${encodeURIComponent(routineId)}/origin-sessions`,
  )

/** Rutinens samtale — hvor man SER hvad den gjorde, og kan svare den.
 *
 *  Personlige rutiner får deres egen session (`routine-{id}`); system-rutiner
 *  peger på den nyeste autonome session, fordi det er dér deres arbejde faktisk
 *  ligger (målt 15/11-2026: nul `routine_runs` for dream/heartbeat/wakeup). */
export const getRoutineChatSession = (config: ApiConfig, routineId: string) =>
  apiFetch<{ session_id: string; title: string; kind: 'routine' | 'origin'; mode?: RoutineBookingMode }>(
    config, `/api/routines/${encodeURIComponent(routineId)}/chat-session`,
  )

/** Send en besked i rutinens samtale.
 *
 *  Går gennem samme stream-endpoint som chat-fladen, så svaret er et rigtigt
 *  visible-run i netop denne session — men uden at røre `SessionContext`, hvis
 *  `select()` ville kapre den samtale man sad i. SSE'en læses ikke: vi venter
 *  til strømmen lukker og henter så sessionen igen. */
export async function sendRoutineMessage(
  config: ApiConfig, sessionId: string, message: string,
): Promise<void> {
  const res = await fetch(`${config.apiBaseUrl}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(config.authToken ? { Authorization: `Bearer ${config.authToken}` } : {}),
    },
    body: JSON.stringify({ session_id: sessionId, message }),
  })
  if (!res.ok) throw new Error(`Kunne ikke sende beskeden (HTTP ${res.status})`)
  // Læs strømmen til ende: først da er svaret persisteret på serveren.
  await res.text()
}
