/** Mission Control datalag — fetchers mod Centralen (/central/*).
 *  Desk-MC beholdes, men henter nu fra Centralen i stedet for /mc/*. Interfacene er
 *  uændrede: /central-svarene mappes ind i de eksisterende former så de forbrugende
 *  komponenter (RunsTable/AgentRoster/CostPanel/EventStream) er urørte.
 *  Eget modul (ikke i api.ts) så det store api.ts ikke vokser. Løse defensive typer:
 *  backend-formerne er kendt, men UI'et skal aldrig vælte på et manglende felt. */
import { apiFetch, type ApiConfig } from './api'
import { sharedRead } from './sharedRead'

export interface McRun {
  run_id: string
  lane?: string
  provider?: string
  model?: string
  status?: string
  started_at?: string
  finished_at?: string
  text_preview?: string
  error?: string | null
  capability_id?: string | null
}

export interface McRunsResponse {
  active_run?: { run_id?: string; status?: string } | null
  last_outcome?: unknown
  recent_runs: McRun[]
  summary?: { active: boolean; recent_count: number; failed_count: number }
}

export async function getMcRuns(config: ApiConfig, limit = 20): Promise<McRunsResponse> {
  const r = await apiFetch<{
    runs?: McRun[]
    count?: number
    failed_count?: number
    degraded?: boolean
    error_type?: string
  }>(
    config,
    `/central/runs?limit=${limit}`,
  )
  if (r.degraded) {
    throw new Error(`kørslerne kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  const recent = r.runs ?? []
  const activeRun = recent.find((item) => {
    const s = String(item.status || '').toLowerCase()
    return s === 'running' || s === 'active' || s === 'working'
  }) ?? null
  return {
    active_run: activeRun ? { run_id: activeRun.run_id, status: activeRun.status } : null,
    last_outcome: null,
    recent_runs: recent,
    summary: {
      active: Boolean(activeRun),
      recent_count: r.count ?? recent.length,
      failed_count: r.failed_count ?? 0,
    },
  }
}

export interface McRunStep { kind: string; at?: string; summary?: string; tool?: string }
export interface McRunDetail { run: McRun | null; found: boolean; steps: McRunStep[] }

export async function getMcRunDetail(config: ApiConfig, runId: string): Promise<McRunDetail> {
  const r = await apiFetch<{
    run?: McRun | null
    found?: boolean
    degraded?: boolean
    error_type?: string
  }>(
    config,
    `/central/runs/${encodeURIComponent(runId)}`,
  )
  if (r.degraded) {
    throw new Error(`kørselsdetalje kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  // /central leverer ingen steps — hold komponenterne robuste med tom liste.
  return { run: r.run ?? null, found: r.found ?? false, steps: [] }
}

export interface McAgent {
  agent_id: string
  name?: string
  role?: string
  kind?: string
  status?: string
  goal?: string
  tokens_burned?: number
  message_count?: number
  run_count?: number
  tool_call_count?: number
  last_activity?: string | null
}

export interface McAgentsResponse {
  agents: McAgent[]
  summary?: {
    agent_count?: number
    active_count?: number
    completed_count?: number
    failed_count?: number
    token_burn_total?: number
  }
}

export async function getMcAgents(config: ApiConfig, limit = 100): Promise<McAgentsResponse> {
  const r = await apiFetch<{
    agents?: McAgent[]
    count?: number
    degraded?: boolean
    error_type?: string
  }>(
    config,
    `/central/agents?limit=${limit}`,
  )
  if (r.degraded) {
    throw new Error(`agenterne kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  const agents = r.agents ?? []
  // /central leverer ingen summary — beregn den defensivt fra agents-arrayet.
  const active_count = agents.filter((a) =>
    ['active', 'running', 'starting'].includes(String(a.status || '').toLowerCase()),
  ).length
  const completed_count = agents.filter((a) => a.status === 'completed').length
  const failed_count = agents.filter(
    (a) => a.status === 'failed' || a.status === 'cancelled',
  ).length
  const token_burn_total = agents.reduce((sum, a) => sum + (a.tokens_burned ?? 0), 0)
  return {
    agents,
    summary: {
      agent_count: r.count ?? agents.length,
      active_count,
      completed_count,
      failed_count,
      token_burn_total,
    },
  }
}

export interface McScheduledTask {
  task_id: string
  focus?: string
  run_at?: string
  status?: string
  source?: string
}

export async function getMcScheduledTasks(config: ApiConfig, limit = 20): Promise<McScheduledTask[]> {
  const r = await apiFetch<{ tasks?: McScheduledTask[]; degraded?: boolean; error_type?: string }>(
    config,
    `/central/queues/scheduled?limit=${limit}`,
  )
  if (r.degraded) {
    throw new Error(`planlagte opgaver kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  return r.tasks ?? []
}

/** Faktisk form fra ledger.daily_cost_summary: én række pr. dag PR. lane. */
export interface McDailyCost {
  day?: string
  lane?: string
  calls?: number
  total_tokens?: number
  total_cost?: number
}

/** Rå costs-daily-payload, delt mellem ALLE forbrugere.
 *  Rod: /central/costs-daily blev hentet 80 gange i minuttet (CostPanel + getMcOverviewSafe,
 *  hver med eget poll-interval) — for data der opdateres ÉN gang i døgnet. Ét delt kald med
 *  lang TTL i stedet. */
async function readCostsDailyRaw(
  config: ApiConfig,
): Promise<{ days?: McDailyCost[]; today_cost?: number; degraded?: boolean; error_type?: string }> {
  return sharedRead(
    `costs-daily:${config.apiBaseUrl}`,
    () => apiFetch<{
      days?: McDailyCost[]
      today_cost?: number
      degraded?: boolean
      error_type?: string
    }>(config, '/central/costs-daily'),
    { ttlMs: 60_000, streamingTtlMs: 120_000 },
  )
}

export async function getMcCostsDaily(config: ApiConfig, _days = 30): Promise<McDailyCost[]> {
  const r = await readCostsDailyRaw(config)
  if (r.degraded) {
    throw new Error(`forbrugsdata kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  return r.days ?? []
}

export interface McEvent {
  id?: number
  kind?: string
  family?: string
  payload?: Record<string, unknown>
  created_at?: string
}

export async function getMcEvents(config: ApiConfig, limit = 50, family?: string): Promise<McEvent[]> {
  const q = family ? `?limit=${limit}&family=${encodeURIComponent(family)}` : `?limit=${limit}`
  const r = await apiFetch<{ items?: McEvent[]; degraded?: boolean; error_type?: string }>(
    config,
    `/central/events${q}`,
  )
  if (r.degraded) {
    throw new Error(`hændelser kunne ikke læses (${r.error_type || 'degraded'})`)
  }
  return r.items ?? []
}

/** Prompt-lageret (`visible_prompt_manifest`) — hvad der blev sendt, og hvad det
 *  blev sendt fra. Ruten er `/mc`, ikke `/central`: lageret er en projektion af
 *  en lokal tabel som `/central` ikke har nogen kilde til. */
export interface McPromptTur {
  run_id: string
  model?: string
  total_chars?: number
  created_at?: string
}

export interface McPromptManifest {
  ok?: boolean
  error?: string
  sektioner?: { antal?: number; tegn?: number }
  ture?: number
  runder?: number
  seneste?: McPromptTur[]
}

export async function getMcPromptManifest(
  config: ApiConfig,
  limit = 10,
): Promise<McPromptManifest> {
  return apiFetch<McPromptManifest>(config, `/mc/prompt-manifest?limit=${limit}`)
}

export interface McOverview {
  ok?: boolean
  events?: number
  total_cost_usd?: number
  visible_execution?: unknown
}

export async function getMcOverviewSafe(config: ApiConfig): Promise<McOverview> {
  // /central/overview findes ikke — byg et blødt overblik fra costs-daily.
  // Kaldet er wrappet i catch hos forbrugeren; hold det minimalt og robust.
  // Deler cache med getMcCostsDaily → samme endpoint hentes ikke to gange.
  const r = await readCostsDailyRaw(config)
  return {
    ok: true,
    events: 0,
    total_cost_usd: r.today_cost ?? 0,
    visible_execution: undefined,
  }
}
