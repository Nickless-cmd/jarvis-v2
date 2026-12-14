import { apiFetch, type ApiConfig } from './api'

/**
 * External AI Workforce — en VISNING af `core.services.nexus_observability.snapshot`.
 * Formen herunder er læst fra serverens `snapshot()`; felter projektionen ikke
 * har, er IKKE opfundet her (de vises som `unknown` i fladen).
 *
 * VIGTIGT (målt 4/12-2026): snapshot'en er i dag kun eksponeret som MCP-værktøj
 * (`nexus_observability`) og operation (`observability.trace`) — der findes ingen
 * HTTP-rute Desk kan kalde. `NEXUS_OBSERVABILITY_PATH` er den rute fladen
 * FORVENTER; findes den ikke (404), viser fladen det ærligt i stedet for at gætte.
 */
export const NEXUS_OBSERVABILITY_PATH = '/cowork/nexus/observability'

export const STAGE_ORDER = ['produced', 'queued', 'delivered', 'accepted', 'woken', 'processed', 'answered'] as const
export type Stage = (typeof STAGE_ORDER)[number]
/** `true`/`false` er målt eller udledt; strengen `unknown` = kilden mangler. */
export type Tri = boolean | 'unknown'
export type StageBasis = 'measured' | 'inferred' | 'unproven' | string

export interface NexusParticipant {
  principal_id: string
  registered: boolean
  display_name: string
  kind: string
  role: string
  mandate_state: string
  capabilities: string[]
  connection_status: {
    webhook_channel: string
    transport_liveness: string
    transport_liveness_reason: string
    last_seen_at: string | null
    last_inbound_at: string | null
    last_accepted_delivery_at: string | null
  }
}

export interface NexusCorrelationRow {
  correlation_id: string
  stage_reached: Record<Stage, Tri>
  stage_basis: Record<Stage, StageBasis>
  latency_s: Record<string, number | null>
}

export interface NexusGateItem {
  message_id: string
  principal: string
  thread_id: string
  correlation_id: string
  task_id: string
  work_status: string
  reply_status: string
  delivery_status: string
  decision: string
  lineage: { reply_to: unknown; reply_ids: string[]; delegations: unknown[] }
}

export interface NexusTraceStage {
  reached: Tri
  basis: StageBasis
  at: number | null
  source: string
  meaning: string
}

export interface NexusSnapshot {
  generated_at: string
  read_only: boolean
  sources: Record<string, { status: string; detail?: string }>
  participants: Record<string, NexusParticipant>
  correlations: { source_status: string; tracked_correlations: number | 'unknown'; recent: NexusCorrelationRow[] | 'unknown' }
  response_gate?: { status: string; error?: string; items?: NexusGateItem[]; counts?: Record<string, number> }
  trace?: { correlation_id: string; stages: Record<Stage, NexusTraceStage> }
}

/** Ren læsning. `correlationId` beder serveren om `trace` — den skriver intet. */
export async function getNexusObservability(
  config: ApiConfig, opts: { correlationId?: string; principalId?: string; limit?: number } = {},
): Promise<NexusSnapshot> {
  const q = new URLSearchParams()
  if (opts.correlationId) q.set('correlation_id', opts.correlationId)
  if (opts.principalId) q.set('principal_id', opts.principalId)
  if (opts.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return apiFetch<NexusSnapshot>(config, NEXUS_OBSERVABILITY_PATH + (qs ? `?${qs}` : ''), { retries: 0 })
}
