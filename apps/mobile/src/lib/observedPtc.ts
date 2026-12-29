import type { PersistedBlock } from './persistedBlocks'
import type { ContentBlock } from './sseProtocol'
import type { StreamState } from './streamReducer'
import type { PtcChild } from './sseProtocol'

function decodeChild(parent: string, p: Record<string, unknown>): PtcChild | undefined {
  const { tool_use_id: id, tool, seq, detail, status, duration_ms: duration } = p
  // The bridge bounds a single program at MAX_CALLS (64).
  if (typeof id !== 'string' || !id.trim() || parent === id
    || typeof seq !== 'number' || !Number.isSafeInteger(seq) || seq < 1 || seq > 64
    || typeof tool !== 'string' || !/^[a-zA-Z_][a-zA-Z0-9_]{0,95}$/.test(tool)
    || typeof detail !== 'string' || !detail.trim() || detail.length > 128 || /[\r\n]/.test(detail)
    || (status !== 'running' && status !== 'done' && status !== 'error' && status !== 'unknown')) return

  const next: PtcChild = { id, seq, tool, detail, status }
  if (status !== 'running' && !(status === 'unknown' && duration == null)) {
    if (typeof duration !== 'number' || !Number.isSafeInteger(duration) || duration < 0) return
    next.durationMs = duration
  }
  return next
}

// Persisted observations are terminal only. The containing result owns both
// the parent and round identity. Never interpret result content or wrapper code.
export function restoredPtc(parent: string, data: unknown): PtcChild[] | undefined {
  if (!parent.trim() || !Array.isArray(data)) return
  const children: PtcChild[] = []
  for (const row of data.slice(0, 64)) {
    if (!row || typeof row !== 'object') continue
    const next = decodeChild(parent, row)
    if (!next || next.status === 'running' || children.some(c => c.id === next.id || c.seq === next.seq)) continue
    children.push(next)
  }
  return children.length ? children.sort((a, b) => a.seq - b.seq) : undefined
}

// Never allocate a block index for an observation. Server indexes still belong
// to the wrapper and subsequent model output, even during replay.
export function observePtc(state: StreamState, p: Record<string, unknown>): StreamState {
  if (!p) return state
  const { run_id: run, round_key: round, parent_tool_use_id: parent } = p
  if (state.status !== 'working' || !state.activeRunId || run !== state.activeRunId
    || !state.aktuelRunde || round !== state.aktuelRunde
    || typeof parent !== 'string' || !parent.trim()) return state
  const next = decodeChild(parent, p)
  if (!next) return state
  const { id, seq, status, tool, detail } = next

  const index = state.blocks.findIndex(b => b?.type === 'tool_use' && b.id === parent && b.roundKey === round)
  const batch = state.blocks[index]
  if (batch?.type !== 'tool_use' || batch.name !== 'run_code' || batch.registeredPresentation
    || batch.status !== 'running' || batch.roundComplete) return state

  const children = batch.ptcChildren ?? []
  const old = children.find(c => c.id === id || c.seq === seq)
  if (old && (old.id !== id || old.seq !== seq || old.status !== 'running' || status === 'running'
    || old.tool !== tool || old.detail !== detail)) return state
  const ptcChildren = old ? children.map(c => c === old ? next : c) : [...children, next].sort((a, b) => a.seq - b.seq)
  const blocks = state.blocks.slice()
  blocks[index] = { ...batch, ptcChildren }
  return { ...state, blocks }
}

type Tool = Extract<ContentBlock, {type: 'tool_use'}>

export function closePtc(b: Tool): Tool {
  if (!b.ptcChildren) return b
  return { ...b, roundComplete: true, ptcChildren: b.ptcChildren.map(c =>
    c.status === 'running' ? {...c, status: 'unknown'} : c) }
}

export function ptcRound(state: StreamState, p: Record<string, unknown>, start: boolean): StreamState {
  const key = p?.round_key
  if (state.status !== 'working' || !state.activeRunId || p?.run_id !== state.activeRunId
    || typeof key !== 'string' || !key.trim()) return state
  if (start) return { ...state, aktuelRunde: key }
  return { ...state, aktuelRunde: state.aktuelRunde === key ? null : state.aktuelRunde,
    blocks: state.blocks.map(b => b?.type === 'tool_use' && b.roundKey === key && b.name === 'run_code'
      ? { ...closePtc(b), roundComplete: true } : b) }
}

export function ptcResult(b: PersistedBlock, blocks: PersistedBlock[]) {
  if (b.name !== 'run_code' || typeof b.id !== 'string' || typeof b.round_key !== 'string' || !b.round_key.trim()) return
  const result = blocks.find(r => r.type === 'tool_result' && r.tool_use_id === b.id && r.round_key === b.round_key)
  return restoredPtc(b.id, result?.ptc_children)
}

export function ptcSummary(items: {ptcChildren?: PtcChild[]}[]) {
  const children = items.flatMap(i => i.ptcChildren ?? [])
  const errors = children.filter(c => c.status === 'error').length
  return children.length ? children.length + ' underkald' + (errors ? ' · ' + errors + ' fejl' : '') : ''
}
