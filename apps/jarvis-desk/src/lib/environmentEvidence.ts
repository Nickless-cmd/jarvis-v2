import { evidenceKey } from './evidenceIdentity'
import { kilderFraTekst, WEB_TOOLS, type Kilde } from './kilder'
import type { ContentBlock } from './sseProtocol'

export interface ToolEvidence {
  round?: string
  id: string
  name: string
  input: Record<string, unknown>
  status: 'running' | 'done' | 'error'
  result?: string
}

export interface SourceEvidence extends Kilde {
  round?: string
  /** Captured with the link, never resolved against a later run's tool map. */
  recordedTool?: ToolEvidence
  run?: string
  message?: string
  at?: string
  toolUseId?: string
  toolName?: string
  input?: Record<string, unknown>
  resultExcerpt?: string
  origin: 'tool_input' | 'tool_result' | 'assistant_text'
}

export interface AgentReference {
  agentId: string
  role?: string
  goal?: string
  status?: string
  dispatchToolUseId: string
}

export interface EnvironmentEvidence {
  tools: ToolEvidence[]
  sources: SourceEvidence[]
  agents: AgentReference[]
}

const AGENT_RESULT_TOOLS = new Set([
  // `Task` er den ENESTE agent-doer siden 10/11-2026. Den manglede her, saa
  // miljoe-feltet var tomt for netop de agenter der faktisk koerer — maalt
  // 11/11-2026 paa et rigtigt Task-svar.
  'Task',
  'scout_agent',
  'explore', // gammelt navn (omdøbt 17/9-2026) — gemte ture bruger det stadig
  'spawn_agent_task',
  'dispatch_code_mode_task',
])

function parsedInput(block: Extract<ContentBlock, { type: 'tool_use' }>): Record<string, unknown> {
  let partial: Record<string, unknown> = {}
  if (block.partialJson) {
    try {
      const value = JSON.parse(block.partialJson)
      if (value && typeof value === 'object' && !Array.isArray(value)) {
        partial = value as Record<string, unknown>
      }
    } catch {
      // A live partial is expected to be invalid until the block completes.
    }
  }
  return { ...partial, ...(block.input ?? {}) }
}

function goalFrom(input: Record<string, unknown>): string | undefined {
  for (const key of ['query', 'goal', 'task', 'prompt', 'description', 'question']) {
    const value = input[key]
    if (typeof value === 'string' && value.trim()) return value.replace(/\s+/g, ' ').trim()
  }
  return undefined
}

/**
 * Pak runtimens indpakning af et tool-resultat ud.
 *
 * Et resultat fra explore/spawn_agent_task når ALDRIG
 * klienten som ren JSON. Fire lag kan ligge udenom, og de kan optræde sammen:
 *
 *   ⚠ <advarsel>\n\n        simple_tool_executor.py (soft_warn)
 *   [UTROET kilde=… ]\n…\n[/UTROET]   untrusted_fencing.py (fence)
 *   \n[keys: …]             simple_tools.py, naar dumpen er klippet ved 8.000 tegn
 *
 * JSON.parse paa den raa streng kaster derfor hver eneste gang. Det var ikke
 * til at se: alle tests fodrede ren, haandskrevet JSON ind.
 */
export function unwrapToolResult(result?: string): string {
  if (!result) return ''
  let tekst = result.trim()
  // Soft-warn staar FOERST, uden for hegnet.
  tekst = tekst.replace(/^⚠[^\n]*\n\n/, '').trim()
  const hegn = tekst.match(/^\[UTROET kilde=[^\]]*\]\n([\s\S]*?)(?:\n\[\/UTROET\])?$/)
  if (hegn) tekst = hegn[1]!.trim()
  // Hale-noten fra en klippet dump er ikke en del af nyttelasten.
  tekst = tekst.replace(/\n\[keys: [\s\S]*$/, '').trim()
  return tekst
}

function objectResult(result?: string): Record<string, unknown> | null {
  const tekst = unwrapToolResult(result)
  if (!tekst) return null
  try {
    const value = JSON.parse(tekst)
    return value && typeof value === 'object' && !Array.isArray(value)
      ? value as Record<string, unknown>
      : null
  } catch {
    return null
  }
}

/** Sidste udvej: en KLIPPET dump er ugyldig JSON, men id'et staar der stadig. */
function agentIdsFraTekst(result?: string): string[] {
  const tekst = unwrapToolResult(result)
  if (!tekst) return []
  return [...tekst.matchAll(/"agent_id"\s*:\s*"([^"]+)"/g)].map((m) => m[1]!)
}

function textValue(value: unknown): string | undefined {
  return typeof value === 'string' && value.trim() ? value.trim() : undefined
}

/** Statusser der beskriver et UDFALD — sande ogsaa efter kaldet er slut. */
const UDFALDS_STATUS = new Set([
  'completed', 'succeeded', 'success', 'done', 'finished',
  'failed', 'error', 'cancelled', 'canceled', 'aborted', 'interrupted',
  'timed_out', 'timeout', 'expired', 'stuck', 'orphaned',
])

/** Kun et udfald er sandt om en agent efter dispatch-kaldet er returneret.
 *
 * `Task` svarer med det samme og kører videre i minutter: maalt 11/11-2026 bar
 * 41 Task-kald i én session alle `assignment_status: "queued"`. `queued` staar i
 * `AKTIVE` i agentSynlighed, saa hver raekke paastod «koerer» resten af
 * samtalen — ogsaa efter agenten var faerdig eller doed. En koe-status er
 * HISTORIE, ikke en levetid; nutiden kommer fra projektionen. */
function udfaldsStatus(value: string | undefined): string | undefined {
  return value && UDFALDS_STATUS.has(value.toLowerCase()) ? value : undefined
}

function agentReferences(tool: ToolEvidence): AgentReference[] {
  if (!AGENT_RESULT_TOOLS.has(tool.name)) return []
  // IKKE en tidlig return naar resultatet ikke kan parses: et hegnet, klippet
  // eller endnu-ikke-ankommet resultat er netop de tilfaelde udvejene nedenfor
  // findes for.
  const result = objectResult(tool.result)
  const refs: AgentReference[] = []
  const commonGoal = goalFrom(tool.input)
  const topId = result ? textValue(result.agent_id) : undefined
  if (topId) {
    refs.push({
      agentId: topId,
      role: result ? textValue(result.role) : undefined,
      goal: commonGoal,
      // KUN agent_status. simple_tools.py:2112 filtrerer `status` ud af dumpen,
      // saa den `status` der evt. overlever er TOOLETS — «ok» er ikke en
      // agent-tilstand, og «koerer»-tjekket ville aldrig lyse.
      //
      // `Task` bærer sin tilstand i `assignment_status` (maalt 11/11-2026 paa et
      // rigtigt svar: {agent_id, assignment_id, assignment_status:"queued"}).
      // Uden det faldt status til undefined — og `agentSkalStaaFremme()` skjuler
      // netop en tom status, saa agenten forsvandt selv om navnet kom med.
      //
      // MEN den status er et OJEBLIKBILLEDE fra dispatch, ikke en levetid — se
      // `udfaldsStatus`. Kun et udfald er sandt efter kaldet.
      status: result
        ? udfaldsStatus(textValue(result.agent_status) ?? textValue(result.assignment_status))
        : undefined,
      dispatchToolUseId: tool.id,
    })
  }
  if (result && Array.isArray(result.spawned)) {
    for (const item of result.spawned) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue
      const row = item as Record<string, unknown>
      const agentId = textValue(row.agent_id)
      if (!agentId) continue
      refs.push({
        agentId,
        role: textValue(row.role),
        goal: textValue(row.goal) ?? commonGoal,
        status: udfaldsStatus(textValue(row.status)),
        dispatchToolUseId: tool.id,
      })
    }
  }

  // To sidste udveje, saa fladen ikke er tom netop naar den betyder noget:
  //
  //  1. En KLIPPET dump kan ikke parses, men id'et staar der stadig.
  //  2. En dispatch UNDER koersel har slet intet resultat endnu. Sådan opførte
  //     main sig — en agent-dispatch VAR en agent-raekke — og det er praecis
  //     mens agenten arbejder man vil se den. Raekken har intet agent_id, og
  //     det skal kunne ses paa den: tom agentId betyder «detaljen kan ikke
  //     hentes, men kaldet findes».
  if (refs.length === 0) {
    for (const id of agentIdsFraTekst(tool.result)) {
      refs.push({ agentId: id, goal: commonGoal, dispatchToolUseId: tool.id })
    }
  }
  if (refs.length === 0) {
    // Toolets tilstand ER det eneste vi ved om agenten her. Den oversaettes
    // til en agent-status, saa synligheds-reglen kan bedoemme raekken paa
    // samme maade som en rigtig agent: en fejlet dispatch bliver haengende,
    // en faerdig forsvinder.
    const fraTool = tool.status === 'running' ? 'running'
      : tool.status === 'error' ? 'failed'
        : undefined
    refs.push({
      agentId: '',
      goal: commonGoal,
      status: fraTool,
      dispatchToolUseId: tool.id,
    })
  }
  return refs
}

export function sourceKey(source: SourceEvidence) {
  return JSON.stringify([source.message, source.run, source.url, source.round])
}

function addSource(target: Map<string, SourceEvidence>, source: SourceEvidence): void {
  const key = sourceKey(source)
  if (!target.has(key)) target.set(key, source)
}

export function buildEnvironmentEvidence(
  blockGroups: readonly ContentBlock[][],
  origin?: Pick<SourceEvidence, 'message' | 'run' | 'at'>,
): EnvironmentEvidence {
  const toolMap = new Map<string, ToolEvidence>()
  const assistantTexts: string[] = []

  for (const blocks of blockGroups) {
    for (const block of blocks) {
      if (!block) continue
      if (block.type === 'text') {
        assistantTexts.push(block.text)
        continue
      }
      if (block.type !== 'tool_use' || !block.id) continue
      toolMap.set(evidenceKey(block.id, block.roundKey), {
        round: block.roundKey,
        id: block.id,
        name: block.name,
        input: parsedInput(block),
        status: block.status ?? 'done',
        ...(typeof block.result === 'string' ? { result: block.result } : {}),
      })
    }
  }

  const tools = [...toolMap.values()]
  const sourceMap = new Map<string, SourceEvidence>()
  for (const tool of tools) {
    // Kun WEB_TOOLS giver kilder (se kilder.ts). Foer scannede vi alle
    // tool-resultater, og en laest fil med adresser i blev vist som en kilde.
    if (!WEB_TOOLS.has(tool.name)) continue
    for (const source of kilderFraTekst(JSON.stringify(tool.input))) {
      addSource(sourceMap, {
        ...source,
        round: tool.round, toolUseId: tool.id,
        toolName: tool.name,
        input: tool.input,
        origin: 'tool_input',
      })
    }
    if (tool.result) {
      for (const source of kilderFraTekst(tool.result)) {
        addSource(sourceMap, {
          ...source,
          round: tool.round, toolUseId: tool.id,
          toolName: tool.name,
          input: tool.input,
          resultExcerpt: tool.result.slice(0, 4000),
          origin: 'tool_result',
        })
      }
    }
  }
  // En teksthenvisning til samme URL giver ikke en ekstra kilde uden runde.
  const linked = new Set([...sourceMap.values()].map(s => s.url))
  for (const text of assistantTexts) {
    for (const source of kilderFraTekst(text)) {
      if (!linked.has(source.url)) addSource(sourceMap, { ...source, origin: 'assistant_text' })
    }
  }

  const agentMap = new Map<string, AgentReference>()
  for (const tool of tools) {
    for (const agent of agentReferences(tool)) agentMap.set(agent.agentId, agent)
  }
  const sources = [...sourceMap.values()]
  if (origin) for (const source of sources) {
    Object.assign(source, origin)
    if (source.toolUseId) source.recordedTool = toolMap.get(evidenceKey(source.toolUseId, source.round))
  }
  return { tools, sources, agents: [...agentMap.values()] }
}

export function mergeEnvironmentEvidence(
  ...sets: readonly EnvironmentEvidence[]
): EnvironmentEvidence {
  const tools = new Map<string, ToolEvidence>()
  const sources = new Map<string, SourceEvidence>()
  const agents = new Map<string, AgentReference>()
  for (const set of sets) {
    for (const tool of set.tools) tools.set(evidenceKey(tool.id, tool.round), tool)
    for (const source of set.sources) addSource(sources, source)
    for (const agent of set.agents) agents.set(agent.agentId, agent)
  }
  return { tools: [...tools.values()], sources: [...sources.values()], agents: [...agents.values()] }
}

export function sourcesForTool(tool: ToolEvidence): SourceEvidence[] {
  const block: ContentBlock = {
    type: 'tool_use', id: tool.id, roundKey: tool.round, name: tool.name, input: tool.input,
    status: tool.status, ...(tool.result === undefined ? {} : { result: tool.result }),
  }
  return buildEnvironmentEvidence([[block]]).sources
}
