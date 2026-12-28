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
  // Only accept the display projection. Never fall back to arguments, raw results or wrapper code.
  if (typeof p.command_preview === 'string' && p.command_preview.trim() && p.command_preview.length <= 2048) {
    next.commandPreview = p.command_preview
    if (p.preview_truncated === true) next.previewTruncated = true
    if (status === 'done' || (status === 'error' && !p.failure_reason)) {
      if (typeof p.output_preview === 'string' && p.output_preview.length <= 8192) next.outputPreview = p.output_preview
      if (tool === 'bash' && typeof p.exit_code === 'number' && Number.isSafeInteger(p.exit_code)) next.exitCode = p.exit_code
    }
  }
  const reason = p.failure_reason
  if (tool === 'bash' && status === 'error' && (reason === 'denied' || reason === 'cancelled')) {
    next.failureReason = reason
  }
  if (status !== 'running') {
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
