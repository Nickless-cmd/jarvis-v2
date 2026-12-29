import { matchToolIndex } from './toolRoundMatch'
import type { StreamState } from './streamReducer'
import type { ContentBlock, ContentBlockStartEvent, SystemEvent } from './sseProtocol'
import { observePtc } from './observedPtc'

const LIVE_TOOL_OUTPUT_MAX_CHARS = 65_536

const FEJL_STATUS = new Set(['error', 'failed', 'blocked', 'denied', 'rejected', 'timeout', 'cancelled', 'canceled'])
export function udfaldsStatus(status: string | undefined): 'running' | 'done' | 'error' | undefined {
  if (!status) return undefined
  if (status === 'running' || status === 'pending' || status === 'started') return 'running'
  return FEJL_STATUS.has(status) ? 'error' : 'done'
}

type ToolBlock = Extract<ContentBlock, { type: 'tool_use' }>
type ToolStart = Extract<ContentBlockStartEvent['content_block'], { type: 'tool_use' }>

// Even an opaque script has an authoritative terminal result. A reconnect
// can repeat its start and working step before the next sibling completes.
function closedScript(b: ToolBlock): boolean {
  return !!b.roundKey && !!b.id && !b.registeredPresentation
    && /^(?:operator_)?(?:bash|run_code)$/.test(b.name)
    && (b.roundComplete === true || b.status === 'done' || b.status === 'error')
}

export function replayedScript(b: ToolBlock, start: ToolStart): boolean {
  return b.id === start.id && b.name === start.name && b.roundKey === start.round_key
    && (!!b.ptcChildren || closedScript(b))
}

export function streamToolProgress(state: StreamState, event: SystemEvent): StreamState {
  if (event.kind === 'ptc_subcall') return observePtc(state, event.payload)
  if (event.kind === 'tool_result') {
    const tr = event.payload
    if (typeof tr.tool_use_id !== 'string' || (tr.run_id && state.activeRunId && tr.run_id !== state.activeRunId)) return state
    const idx = matchToolIndex(state.blocks, tr.tool_use_id, tr.round_key)
    if (idx == null) return state
    const b = state.blocks[idx]
    if (b?.type !== 'tool_use') return state
    const blocks = state.blocks.slice()
    blocks[idx] = {
      ...b,
      status: typeof tr.status === 'string' ? udfaldsStatus(tr.status) ?? b.status : b.status,
      result: typeof tr.result === 'string' ? tr.result : b.result,
      liveOutput: undefined,
      liveOutputSeq: undefined,
      liveOutputTruncated: undefined,
    }
    return { ...state, blocks }
  }
  if (event.kind === 'tool_output_delta') {
    const p = event.payload as {
      run_id?: unknown
      tool_use_id?: unknown
      seq?: unknown
      chunk?: unknown
      truncated?: unknown
    }
    if (typeof p.run_id !== 'string' || p.run_id !== state.activeRunId
      || typeof p.tool_use_id !== 'string' || typeof p.seq !== 'number'
      || !Number.isFinite(p.seq) || typeof p.chunk !== 'string') return state
    const idx = matchToolIndex(state.blocks, p.tool_use_id, event.payload.round_key)
    if (idx == null) return state
    const current = state.blocks[idx]
    if (!current || current.type !== 'tool_use'
      || (current.status ?? 'running') !== 'running'
      || p.seq <= (current.liveOutputSeq ?? 0)) return state
    const combined = (current.liveOutput ?? '') + p.chunk
    const clientTruncated = combined.length > LIVE_TOOL_OUTPUT_MAX_CHARS
    const blocks = state.blocks.slice()
    blocks[idx] = {
      ...current,
      liveOutput: clientTruncated ? combined.slice(-LIVE_TOOL_OUTPUT_MAX_CHARS) : combined,
      liveOutputSeq: p.seq,
      liveOutputTruncated: current.liveOutputTruncated || p.truncated === true || clientTruncated,
    }
    return { ...state, blocks }
  }
  if (event.kind !== 'working_step') return state // ukendt kind → ignorér gracefully
  const p = event.payload as { tool_id?: string; status?: string; result?: string; detail?: string; action?: string; run_id?: string; round_key?: string }
  // ── STEPPET HØRER TIL ET RUN (1/12-2026) ────────────────────────────
  //
  // `workingStep` er global i state, men beskrivelsen tilhører ÉN
  // rundelinje. En wakeup i samme session har sit eget run-id og skriver i
  // samme state — uden denne vagt kunne dens statusopdatering ændre den
  // forrige turs beskrivelse. Mangler `run_id` (ældre replay), bevares
  // bagudkompatibiliteten: så er der intet at kontrollere imod.
  if (p.run_id && state.activeRunId && p.run_id !== state.activeRunId) return state
  // ── Thinking rydder stadig beskrivelsen (1/12-2026) ─────────────────
  //
  // Fristelsen var at lade `detail` fra et thinking-step opdatere linjen
  // direkte. Det må vi ikke: serverens thinking-details er INTERNE —
  // «Thinking via deepseek/…», «Tænker videre · runde N», «Generation
  // complete», «Grounding response from N capability results» — og
  // `isMeaningfulStatus` accepterer dem alle (målt: alle fire returnerer
  // true). De ville derfor lække både ind i code modes rundelinje OG i
  // Chat Modes synteseskinne, som læser samme `workingStep` gennem
  // `synthesisLines` → `visibleSynthesis` → `calmStatus`.
  //
  // Bjørns krav («Thinking mellem værktøjskald skal kunne opdatere den
  // levende beskrivelse») opfyldes i PRÆSENTATIONEN: når intet kald
  // kører, står linjen i nutid som «Tænker» i stedet for at falde til
  // datid. Dermed er Chat Modes datakilde uændret — den ser præcis det
  // samme som før, og det er beviset for at dens adfærd ikke skred.
  // ── Steppet hører til en RUNDE (autoritativ `round_key`) ──────────────
  //
  // Et run har mange runder. Et forsinket step fra en tidligere runde må ikke ændre den aktuelle rundelinjes beskrivelse:
  // det opdaterer kun sit eget kalds status (nedenfor), aldrig den fælles `workingStep`. Uden `round_key` (ældre server)
  // er der intet at afgøre ud fra, og adfærden er uændret.
  const forsinket = !!p.round_key && !!state.aktuelRunde && p.round_key !== state.aktuelRunde
  const runde = p.round_key ?? state.aktuelRunde ?? null
  if (p.action === 'thinking' && !p.tool_id) return forsinket ? state : { ...state, workingStep: null, workingStepRunde: runde }
  // Surface seneste progress-tekst (også steps uden tool_id).
  const step = p.detail ?? p.action ?? state.workingStep
  const tekst = forsinket ? { workingStep: state.workingStep, workingStepRunde: state.workingStepRunde } : { workingStep: step, workingStepRunde: runde }
  if (!p.tool_id) return forsinket ? state : { ...state, ...tekst }
  const idx = matchToolIndex(state.blocks, p.tool_id, p.round_key)
  if (idx === null) return state
  if (idx === undefined) return { ...state, ...tekst }
  const blocks = state.blocks.slice()
  const b = blocks[idx]
  if (b && b.type === 'tool_use') {
    if (b.ptcChildren && (b.roundComplete || b.status !== 'running')) return state
    if (closedScript(b) && (!p.status || udfaldsStatus(p.status) === 'running')) return state
    const nextStatus = (p.status as 'running' | 'done' | 'error') ?? b.status
    const terminal = nextStatus === 'done' || nextStatus === 'error'
    blocks[idx] = {
      ...b,
      status: nextStatus,
      result: p.result ?? b.result,
      liveOutput: terminal ? undefined : b.liveOutput,
      liveOutputSeq: terminal ? undefined : b.liveOutputSeq,
      liveOutputTruncated: terminal ? undefined : b.liveOutputTruncated,
    }
  }
  return { ...state, blocks, ...tekst }
}
