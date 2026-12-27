import { apiFetch, type ApiConfig } from './api'
import { sharedRead } from './sharedRead'

export interface QueueItem {
  id: string
  kind: 'initiative' | 'capability' | 'tool_intent' | 'file_edit' | 'proposal'
  title: string
  detail: string
  source: string
  diff?: string
}
export interface CoworkPlan { id: string; title: string; scope?: string
  status: string; steps_done: number; steps_total: number }
export interface CoworkChannel { name: string; online: boolean; unread: number }
export interface CoworkTodo { id: string; content: string; scope?: string
  status: string; expires_at?: string }

export async function getCoworkQueue(config: ApiConfig): Promise<QueueItem[]> {
  const d = await apiFetch<{ items: QueueItem[] }>(config, '/cowork/queue')
  return d.items ?? []
}
export async function getCoworkPlans(config: ApiConfig): Promise<CoworkPlan[]> {
  const d = await apiFetch<{ plans: CoworkPlan[] }>(config, '/cowork/plans')
  return d.plans ?? []
}
export async function getCoworkTodos(config: ApiConfig): Promise<CoworkTodo[]> {
  const d = await apiFetch<{ todos: CoworkTodo[] }>(config, '/cowork/todos')
  return d.todos ?? []
}
export async function getCoworkChannels(config: ApiConfig): Promise<CoworkChannel[]> {
  const d = await apiFetch<{ channels: CoworkChannel[] }>(config, '/cowork/channels')
  return d.channels ?? []
}
export async function resolveQueueItem(config: ApiConfig, id: string, decision: 'approve' | 'reject'): Promise<void> {
  await apiFetch(config, `/cowork/queue/${encodeURIComponent(id)}/${decision}`, { method: 'POST' })
}

// ── Cross-user share-guard (§4.4) ──────────────────────────────────────────
export interface ShareDecision {
  id: string
  session_id: string
  current_user_id: string
  mentioned_users: string[]
  text_preview: string
  scope?: string
  status: string
  created_at: string
}

export async function getShareGuard(config: ApiConfig): Promise<ShareDecision[]> {
  const d = await apiFetch<{ pending: ShareDecision[] }>(config, '/cowork/share-guard')
  return d.pending ?? []
}

export async function resolveShareGuard(config: ApiConfig, id: string, shared: boolean): Promise<void> {
  await apiFetch(config, `/cowork/share-guard/${encodeURIComponent(id)}/resolve?shared=${shared}`, { method: 'POST' })
}

// ── UI-panel-kald (§8.2) ───────────────────────────────────────────────────
export interface UiPanelRequest {
  id: string
  panel: 'preview' | 'right' | 'files' | 'file_tree' | 'settings' | 'canvas'
  action?: 'open' | 'close'
  session_id: string
  detail: string
  scope?: string
  status: string
  created_at: string
}

export async function getUiPanelPending(config: ApiConfig): Promise<UiPanelRequest[]> {
  // Gennem det delte læse-lag (9/11-2026). Målt samme dag: desk'en sendte
  // 140 kald/min til denne rute fra 12 faner, fordi hver fane har sin egen
  // UiPanelWatcher. Ruten er en ren læsning (`list_pending`), så et delt svar
  // indenfor TTL kan ikke skjule noget — ack'en er en separat POST.
  const d = await sharedRead(
    `ui-panel-pending:${config.apiBaseUrl}`,
    () => apiFetch<{ pending: UiPanelRequest[] }>(config, '/cowork/ui-panel/pending'),
    { ttlMs: 3_000, streamingTtlMs: 3_000 },
  )
  return d.pending ?? []
}

export async function ackUiPanel(config: ApiConfig, id: string): Promise<void> {
  await apiFetch(config, `/cowork/ui-panel/${encodeURIComponent(id)}/ack`, { method: 'POST' })
}

// §19.5: agent dispatch i cowork command center. buildAgentDispatchView mapper
// resultatet fra backend (agent_dispatch.dispatch_code_mode_task) til visnings-rækker.
export type AgentStatus = 'planned' | 'running' | 'done' | 'error'

export interface AgentDispatchEntry {
  role: string
  goal: string
  parallel: boolean
  status: AgentStatus
  agentId?: string
}

export interface AgentDispatchView {
  mode: 'inline' | 'dispatch'
  decision: string
  entries: AgentDispatchEntry[]
  summary: { total: number; running: number; done: number; planned: number; error: number }
}

export function buildAgentDispatchView(result: Record<string, unknown> | null | undefined): AgentDispatchView {
  const mode = (result?.mode === 'dispatch' ? 'dispatch' : 'inline') as AgentDispatchView['mode']
  const decision = String((result?.decision as { reason?: string } | undefined)?.reason ?? '')
  const plan = Array.isArray(result?.plan) ? (result!.plan as Record<string, unknown>[]) : []
  const spawned = Array.isArray(result?.spawned) ? (result!.spawned as Record<string, unknown>[]) : []

  const entries: AgentDispatchEntry[] = plan.map((p, i) => {
    const sp = spawned[i] as { agent_id?: string; error?: string } | undefined
    let status: AgentStatus = 'planned'
    if (sp?.error) status = 'error'
    else if (sp?.agent_id) status = 'running'
    return {
      role: String(p.role ?? ''),
      goal: String(p.goal ?? ''),
      parallel: Boolean(p.parallel),
      status,
      agentId: sp?.agent_id,
    }
  })

  const summary = {
    total: entries.length,
    running: entries.filter((e) => e.status === 'running').length,
    done: entries.filter((e) => e.status === 'done').length,
    planned: entries.filter((e) => e.status === 'planned').length,
    error: entries.filter((e) => e.status === 'error').length,
  }
  return { mode, decision, entries, summary }
}

// Aktive dispatch-agenter fra /cowork/agents (agent_registry-rækker).
export interface ActiveAgent {
  agent_id: string
  role: string
  goal: string
  scope?: string
  status: string
  parent: string
  tokens_burned: number
}

export async function getCoworkAgents(config: ApiConfig): Promise<ActiveAgent[]> {
  const d = await apiFetch<{ agents: ActiveAgent[] }>(config, '/cowork/agents')
  return d.agents ?? []
}

function _mapAgentStatus(raw: string): AgentStatus {
  const s = (raw || '').toLowerCase()
  if (s === 'active' || s === 'starting' || s === 'running') return 'running'
  if (s === 'queued' || s === 'pending') return 'planned'
  if (s === 'completed' || s === 'done') return 'done'
  if (s === 'failed' || s === 'error' || s === 'cancelled' || s === 'expired') return 'error'
  return 'running'
}

export function activeAgentsToView(agents: ActiveAgent[]): AgentDispatchView {
  const entries: AgentDispatchEntry[] = (agents ?? []).map((a) => ({
    role: a.role,
    goal: a.goal,
    parallel: a.parent === 'jarvis' || !a.parent,
    status: _mapAgentStatus(a.status),
    agentId: a.agent_id,
  }))
  return {
    mode: entries.length > 0 ? 'dispatch' : 'inline',
    decision: `${entries.length} aktive`,
    entries,
    summary: {
      total: entries.length,
      running: entries.filter((e) => e.status === 'running').length,
      done: entries.filter((e) => e.status === 'done').length,
      planned: entries.filter((e) => e.status === 'planned').length,
      error: entries.filter((e) => e.status === 'error').length,
    },
  }
}

export interface AccountProfile {
  user_id: string
  email: string
  email_verified: boolean
  language: string
  role: 'owner' | 'partner' | 'member' | 'guest'
  tier: string
  google_linked?: boolean
}

export async function getAccountMe(config: ApiConfig): Promise<AccountProfile> {
  return apiFetch<AccountProfile>(config, '/account/me')
}

export async function createCoworkTodo(config: ApiConfig, content: string): Promise<void> {
  await apiFetch(config, '/cowork/todos', { method: 'POST', body: { content } })
}

export async function setCoworkTodoStatus(config: ApiConfig, id: string, status: string): Promise<void> {
  await apiFetch(config, `/cowork/todos/${id}/status`, { method: 'POST', body: { status } })
}

export async function deleteCoworkTodo(config: ApiConfig, id: string): Promise<void> {
  await apiFetch(config, `/cowork/todos/${id}`, { method: 'DELETE' })
}

export async function setCoworkTodoExpiry(config: ApiConfig, id: string, expiresAt: string | null): Promise<void> {
  await apiFetch(config, `/cowork/todos/${id}/expiry`, { method: 'POST', body: { expires_at: expiresAt } })
}

export interface QuotaItem {
  kind: 'chat' | 'code' | 'cowork' | 'agent'
  used: number
  limit: number | null
  remaining: number | null
  warn: boolean
}
export interface QuotaOverview { tier: string; items: QuotaItem[] }

export async function getAccountQuota(config: ApiConfig): Promise<QuotaOverview> {
  return apiFetch<QuotaOverview>(config, '/account/quota')
}

export async function setAccountLanguage(config: ApiConfig, language: string): Promise<void> {
  await apiFetch(config, '/account/language', { method: 'PATCH', body: { language } })
}

export interface WorkspaceOverview {
  path_name: string
  files: number
  disk_bytes: number
  encrypted: boolean
  trusted: boolean
}

export async function getAccountWorkspace(config: ApiConfig): Promise<WorkspaceOverview> {
  return apiFetch<WorkspaceOverview>(config, '/account/workspace')
}

export interface MemoryOverview {
  memory_md: string
  user_md: string
  recent_sensory: { id: string; content: string; modality?: string }[]
  brain_count: number
}

export async function getAccountMemory(config: ApiConfig): Promise<MemoryOverview> {
  return apiFetch<MemoryOverview>(config, '/account/memory')
}

export async function searchAccountMemory(config: ApiConfig, q: string): Promise<{ id: string; content: string }[]> {
  const d = await apiFetch<{ results: { id: string; content: string }[] }>(config, `/account/memory/search?q=${encodeURIComponent(q)}`)
  return d.results ?? []
}

export interface PermissionMode { mode: string; all: boolean; tools: string[] }
export interface PermissionsOverview { role: string; modes: PermissionMode[]; computer_use_enabled: boolean }

export async function getAccountPermissions(config: ApiConfig): Promise<PermissionsOverview> {
  return apiFetch<PermissionsOverview>(config, '/account/permissions')
}

export async function setComputerUse(config: ApiConfig, enabled: boolean): Promise<void> {
  await apiFetch(config, '/account/computer-use', { method: 'PATCH', body: { enabled } })
}

export interface JarvisLane { lane: string; provider: string | null; model: string | null; active: boolean; credentials_ready: boolean }
export interface JarvisOverview { lanes: JarvisLane[]; visible_options: { provider: string | null; model: string | null }[] }

export async function getJarvisOverview(config: ApiConfig): Promise<JarvisOverview> {
  return apiFetch<JarvisOverview>(config, '/account/jarvis')
}

export async function setVisibleModel(config: ApiConfig, provider: string, model: string): Promise<void> {
  await apiFetch(config, '/account/jarvis/visible-model', { method: 'POST', body: { provider, model } })
}

export interface ConnectedApp { plugin_id: string; name: string; scope?: string
  status: string; detail: string }
export async function getAccountApps(config: ApiConfig): Promise<ConnectedApp[]> {
  const d = await apiFetch<{ apps: ConnectedApp[] }>(config, '/account/apps')
  return d.apps ?? []
}

export interface McpServer { id: string; name: string; url: string }
export async function getAccountMcp(config: ApiConfig): Promise<McpServer[]> {
  const d = await apiFetch<{ servers: McpServer[] }>(config, '/account/mcp')
  return d.servers ?? []
}
export async function addMcpServer(config: ApiConfig, name: string, url: string): Promise<void> {
  await apiFetch(config, '/account/mcp', { method: 'POST', body: { name, url } })
}
export async function removeMcpServer(config: ApiConfig, id: string): Promise<void> {
  await apiFetch(config, `/account/mcp/${id}`, { method: 'DELETE' })
}

/** MCP-tillid (6/9-2026). Registeret er en adressebog; det her er beslutningen.
 *  Uden disse tre kunne man tilføje en server i UI'et og aldrig godkende den
 *  derfra — altså tilføje noget der aldrig kunne bruges. */
export type McpTrustRow = {
  navn: string
  url?: string
  godkendt: boolean
  forbundet: boolean
  vaerktoejer: number
}
export async function getMcpTrust(
  config: ApiConfig,
): Promise<{ servere: McpTrustRow[]; pins: Record<string, unknown> }> {
  return apiFetch(config, '/account/mcp/trust')
}
export async function allowMcpServer(config: ApiConfig, navn: string): Promise<void> {
  await apiFetch(config, `/account/mcp/${encodeURIComponent(navn)}/allow`, { method: 'POST' })
}
export async function revokeMcpServer(config: ApiConfig, navn: string): Promise<void> {
  await apiFetch(config, `/account/mcp/${encodeURIComponent(navn)}/revoke`, { method: 'POST' })
}

/** MCP-markedspladsen (22/11-2026): et kurateret katalog med ét-kliks-installation.
 *
 *  ``installed`` regnes af serveren ud fra den registrerede transport — ikke af
 *  klienten. Derfor kan knappen sige «installeret» uden at klienten selv har
 *  gættet på et navn.
 *
 *  Installation registrerer serveren. Den godkender den IKKE: ``allow`` er
 *  fortsat en separat, eksplicit beslutning, og ruten nægter at gøre det for os.
 */
export type McpCatalogEntry = {
  id: string
  name: string
  description: string
  transport: string
  tools: string[]
  source_url?: string
  installed: boolean
}
export async function getMcpCatalog(config: ApiConfig): Promise<McpCatalogEntry[]> {
  const d = await apiFetch<{ servers: McpCatalogEntry[] }>(config, '/account/mcp/catalog')
  return d.servers ?? []
}
export async function installMcpCatalogEntry(config: ApiConfig, catalogId: string): Promise<void> {
  await apiFetch(config, `/account/mcp/catalog/${encodeURIComponent(catalogId)}/install`, {
    method: 'POST',
  })
}

/** Workbench: operator-kanal, checkpoints og runtime-kontakter. */
export type OperatorChannel = { open: boolean; udloeber_om_s?: number }
export async function getOperatorChannel(
  config: ApiConfig, sessionId?: string,
): Promise<OperatorChannel> {
  const q = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
  return apiFetch(config, `/workbench/operator-channel${q}`)
}
export async function setOperatorChannel(
  config: ApiConfig, open: boolean, sessionId?: string,
): Promise<OperatorChannel> {
  return apiFetch(config, `/workbench/operator-channel/${open ? 'open' : 'close'}`, {
    method: 'POST',
    body: sessionId ? { session_id: sessionId } : {},
  })
}

export type Checkpoint = { sha: string; note?: string; cwd?: string; tid?: number }
export async function getCheckpoints(
  config: ApiConfig, sessionId?: string,
): Promise<{ antal: number; punkter: Checkpoint[] }> {
  const q = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
  return apiFetch(config, `/workbench/checkpoints${q}`)
}
export async function rollbackCheckpoint(
  config: ApiConfig, sessionId?: string,
): Promise<{ status: string; gendannet?: string; error?: string }> {
  return apiFetch(config, '/workbench/checkpoints/rollback', {
    method: 'POST',
    body: sessionId ? { session_id: sessionId } : {},
  })
}

export type RuntimeSwitches = {
  bash_sandbox: { tændt: boolean; bwrap_findes: boolean; aktiv: boolean; note: string }
  env_block: { tændt: boolean }
}
export async function getRuntimeSwitches(config: ApiConfig): Promise<RuntimeSwitches> {
  return apiFetch(config, '/workbench/switches')
}
export async function setRuntimeSwitch(
  config: ApiConfig, navn: 'bash_sandbox' | 'env_block', enabled: boolean,
): Promise<void> {
  await apiFetch(config, `/workbench/switches/${navn}`, { method: 'POST', body: { enabled } })
}

/** Work Queue (6/9-2026): ét sted for alt der venter, kører eller er faldet.
 *
 *  Codex' punkt 2: approvals, runs og tasks lå spredt i flere paneler, så man
 *  skulle vide HVOR man skulle kigge for at vide hvad der foregik. De fem
 *  spande er valgt efter hvad man kan GØRE ved dem — ikke efter hvor de kommer
 *  fra:
 *
 *    venter_paa_mig  — blokerer noget indtil du svarer
 *    aktiv           — kører lige nu, du kan styre eller stoppe
 *    til_gennemsyn   — færdigt, men nogen bør se på det
 *    fejlet          — stoppet utilsigtet, kan prøves igen
 *    faerdig         — historik
 *
 *  Serveren scoper allerede efter bruger: owner ser sine egne plus systemets
 *  ejerløse kørsler, andre kun deres egne (db_visible._run_user_scope).
 */
export type KoeSpand = 'venter_paa_mig' | 'aktiv' | 'til_gennemsyn' | 'fejlet' | 'faerdig'

export interface McRunRow {
  run_id: string
  lane: string
  provider: string | null
  model: string | null
  status: string
  started_at: string
  finished_at: string | null
  text_preview: string | null
}

export async function getMcRuns(
  config: ApiConfig, limit = 30,
): Promise<{ active_run: McRunRow | null; recent_runs: McRunRow[] }> {
  const d = await apiFetch<{ active_run?: McRunRow | null; recent_runs?: McRunRow[] }>(
    config, `/mc/runs?limit=${limit}`,
  )
  return { active_run: d.active_run ?? null, recent_runs: d.recent_runs ?? [] }
}

/** Hvilken spand hører et run til? Ren funktion — testbar uden netværk. */
export function spandForRun(status: string): KoeSpand {
  const s = (status || '').toLowerCase()
  if (s === 'running' || s === 'active' || s === 'streaming' || s === 'working') return 'aktiv'
  if (s === 'failed' || s === 'cancelled' || s === 'error') return 'fejlet'
  // «interrupted» er hverken fejlet eller færdigt: turen blev afbrudt og
  // efterlod noget halvt — det fortjener et blik, ikke en fejlmarkering.
  if (s === 'interrupted') return 'til_gennemsyn'
  return 'faerdig'
}

/** Kontekst-drawer (6/9-2026): hvad gik der ind i sidste tur? */
export interface KontekstResume {
  session_id?: string
  har_data: boolean
  filer: string[]
  udeladt: string[]
  kilder: string[]
  tegn: number
  dele: number
}

export async function getKontekst(
  config: ApiConfig, sessionId: string,
): Promise<KontekstResume> {
  // An empty session selects the server's default conversation. Never ask
  // for it or accept a response without an exact session binding.
  if (!sessionId?.trim()) throw new Error('Vælg en samtale først.')
  const d = await apiFetch<Partial<KontekstResume>>(config, `/workbench/context?session_id=${encodeURIComponent(sessionId)}`)
  if (d?.session_id !== sessionId || typeof d.har_data !== 'boolean') {
    throw Object.assign(new Error('Kontekstsvaret passer ikke til samtalen.'), { retryable: false })
  }
  const names = (values: unknown) => d.har_data && Array.isArray(values)
    ? values.filter((name): name is string => typeof name === 'string' && !!name.trim()) : []
  return {
    session_id: sessionId, har_data: d.har_data,
    filer: names(d.filer), udeladt: names(d.udeladt), kilder: names(d.kilder),
    tegn: typeof d.tegn === 'number' ? d.tegn : 0,
    dele: typeof d.dele === 'number' ? d.dele : 0,
  }
}

/** Maskinens og hans egen tilstand — 441 bytes, modsat /mc/heartbeat på 149 KB.
 *  Den store er hele hans indre liv; til et statusfelt er det spild af båndbredde. */
export type Krop = {
  cpu_pct: number; ram_pct: number; ram_used_gb: number; ram_total_gb: number
  disk_free_gb: number; cpu_temp_c?: number | null
  gpus?: { index: number; util_pct: number; vram_pct: number; temp_c?: number | null }[]
  pressure: 'low' | 'medium' | 'high' | string
  energy_level?: string; drain_label?: string; wake_state?: string
}
export async function getKrop(config: ApiConfig): Promise<{ krop: Krop | null; ts: string }> {
  const d = await apiFetch<{ body?: Krop; ts?: string }>(config, '/central/body')
  return { krop: d.body ?? null, ts: d.ts ?? '' }
}

/** Hvad byggede han svaret på? Sektionerne i prompten for ét run.
 *  `found:false` betyder at posten mangler for netop det run (13 af 200) —
 *  ikke at prompten var tom. */
export type PromptSektion = { label: string; chars: number; pct: number }
export type PromptSammensaetning = {
  run_id: string
  found: boolean
  answer_chars?: number
  total_chars?: number
  section_count?: number
  sections: PromptSektion[]
}
export async function getRunPrompt(
  config: ApiConfig, runId: string,
): Promise<PromptSammensaetning> {
  return apiFetch(config, `/mc/runs/${encodeURIComponent(runId)}/prompt`)
}

/** Subagent-kørsler som arbejdskort. Læser agent_runs, hvor arbejdet faktisk
 *  står — /central/agents' egen `recent` bygger på en dispatch-nerve der
 *  målt 6/9-2026 producerede nul, mens der lå 383 kørsler ved siden af. */
export type AgentArbejde = {
  run_id: string
  agent_id: string
  role: string
  kind: string
  goal: string
  status: string
  execution_mode: string
  model: string
  input_summary: string
  output_summary: string
  started_at: string
  finished_at: string
  tokens: number
  cost_usd: number
}
export async function getAgentArbejde(
  config: ApiConfig, limit = 20,
): Promise<{ runs: AgentArbejde[]; antal: number }> {
  const d = await apiFetch<{ runs?: AgentArbejde[]; antal?: number }>(
    config, `/central/agents/work?limit=${limit}`,
  )
  return { runs: d.runs ?? [], antal: d.antal ?? 0 }
}

/** Hvad er ændret i arbejdstræet — pr. fil, med diff og regel-baserede flag.
 *  `testKoert` kommer fra klienten: tidslinjen ved om turen indeholdt en
 *  testkørsel, og serveren kan ikke se det (tool.completed bærer ikke run_id). */
export type ReviewFil = {
  path: string; added: number; removed: number; binary: boolean; lines?: number
  /** Utracket fil. `git diff HEAD` udelod dem foer, saa en helt ny fil var
   *  usynlig — og «+0» paa en fil paa 400 linjer er et tal der ikke findes. */
  ny?: boolean
}
export type ReviewRisiko = { path: string; regel: string; note: string }
/** Den seneste commit. Sat KUN når arbejdstræet er rent — så panelet kan vise
 *  hvad man LIGE har lavet i stedet for at stå tomt (Bjørn 4/10-2026). */
export type ReviewSeneste = {
  hash: string
  subject: string
  when: string
  files: ReviewFil[]
  added: number
  removed: number
  diff: string
}
export type ReviewAendringer = {
  branch: string
  files: ReviewFil[]
  added: number
  removed: number
  diff: string
  diff_truncated: boolean
  risks: ReviewRisiko[]
  /** Hvilket traee svaret handler om. */
  kilde?: 'server' | 'maskine'
  /** Sat naar vi ikke KUNNE laese traeet. «Ingen aendringer» og «jeg kan ikke
   *  se traeet» er stik modsatte udsagn, og klienten skal sige forskel. */
  fejl?: string
  /** Den seneste commit — kun naar arbejdstraeet er rent. */
  seneste_commit?: ReviewSeneste
}
export async function getReviewAendringer(
  config: ApiConfig,
  testKoert: boolean,
  /** 'server' = runtimens eget repo. 'maskine' = Bjoerns eget, laest over broen. */
  kilde: 'server' | 'maskine' = 'server',
  /** Sti til arbejdstraeet. Kun brugt — og paakraevet — for 'maskine'. */
  rod = '',
): Promise<ReviewAendringer> {
  const q = new URLSearchParams({
    test_koert: testKoert ? 'true' : 'false', kilde, rod,
  })
  return apiFetch(config, `/review/changes?${q.toString()}`)
}

/** Lektier: forslag der venter på en dom, og dem der allerede er i brug.
 *  Godkendelse har en reel virkning — aktive lektier går ind i prompten. */
export type Lektion = {
  id: number
  signature: string
  lesson: string
  source: string
  status: string
  evidence_count: number
  repeated_count: number
  first_at: string
  last_at: string
}
export async function getLektier(
  config: ApiConfig,
): Promise<{ proposed: Lektion[]; active: Lektion[] }> {
  const d = await apiFetch<{ proposed?: Lektion[]; active?: Lektion[] }>(config, '/review/lessons')
  return { proposed: d.proposed ?? [], active: d.active ?? [] }
}
export async function saetLektionStatus(
  config: ApiConfig, id: number, status: 'active' | 'rejected',
): Promise<{ status: string; error?: string }> {
  return apiFetch(config, `/review/lessons/${id}`, { method: 'POST', body: { status } })
}
