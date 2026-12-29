import { evidenceKey } from './evidenceIdentity'
import type { ChatMessage } from './apiTypes'
import type { ContentBlock } from './sseProtocol'
import { unwrapToolResult } from './environmentEvidence'

type Tool = Extract<ContentBlock, { type: 'tool_use' }>
type Status = 'pending' | 'in_progress' | 'completed' | 'paused'
type Fields = Record<string, unknown>
export interface FileExcerpt {
  path: string
  revision?: string
  first: number
  lines: string[]
  clipped: boolean
}
export interface PlanCall {
  id: string
  name: string
  message?: string
  round?: string
  status: Tool['status']
  file?: FileExcerpt
}
export interface WorkStep {
  id: string
  text: string
  status: Status
  event: PlanCall
  calls: PlanCall[]
}
export interface RunPlan {
  run: string
  steps: WorkStep[]
  completeList: boolean
}
type Source = { block: Tool; message?: string }
const events = new Set(['todo_list', 'todo_set', 'todo_add', 'todo_remove', 'todo_update_status'])
const statuses = new Set(['pending', 'in_progress', 'completed', 'paused'])

function fields(value: unknown): value is Fields {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function result(b: Tool): Fields | undefined {
  if (b.status !== 'done' || !b.result || b.resultAfkortet || b.result.length > 65536) return
  try {
    const data: unknown = JSON.parse(unwrapToolResult(b.result))
    if (fields(data) && data.status === 'ok' && !data.error) return data
  } catch { /* An incomplete result cannot confirm a plan or file. */ }
  return undefined
}

/** Only an actual read result can supply a historical line. Never open HEAD. */
export function recordedExcerpt(b: Tool): FileExcerpt | undefined {
  const data = result(b)
  const requested = b.input?.path
  if (!data || typeof data.path !== 'string' || typeof data.text !== 'string' || !data.text ||
      typeof requested !== 'string' || !requested.trim() || /[\r\n\0]/.test(data.path) ||
      !(data.path === requested || (!requested.startsWith('/') && data.path.endsWith('/' + requested)))) return
  const ranged = b.input.start_line != null || b.input.end_line != null
  if (ranged && data.start_line == null) return
  const first = data.start_line ?? 1
  if (typeof first !== 'number' || !Number.isSafeInteger(first) || first < 1) return
  if (b.input.start_line != null && Math.max(1, Number(b.input.start_line)) !== first) return
  const lines = data.text.split('\n')
  const last = first + lines.length - 1
  if (!Number.isSafeInteger(last) || (data.end_line != null && data.end_line !== last)) return
  // The last line of a clipped read may itself be partial.
  if (data.truncated || lines.at(-1) === '') lines.pop()
  if (!lines.length) return
  if (b.input.end_line != null && first + lines.length - 1 > Number(b.input.end_line)) return
  // Only accept a full revision explicitly supplied with the recorded result.
  // A checkout's current HEAD says nothing about a historical read.
  const revision = typeof data.git_sha === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/i.test(data.git_sha)
    ? data.git_sha : undefined
  return { path: data.path, first, lines, clipped: !!data.truncated, ...(revision ? { revision } : {}) }
}

function call({ block: b, message }: Source): PlanCall {
  return { id: b.id, name: b.name, round: b.roundKey, message, status: b.status,
    file: b.name === 'read_file' ? recordedExcerpt(b) : undefined }
}

function step(row: unknown, event: PlanCall, previous?: WorkStep): WorkStep | undefined {
  if (!fields(row) || typeof row.id !== 'string' || !row.id || typeof row.content !== 'string' ||
      !row.content.trim() || typeof row.status !== 'string' || !statuses.has(row.status)) return
  return { id: row.id, text: row.content, status: row.status as Status, event,
    calls: previous?.text === row.content ? previous.calls : [] }
}

/** Replay server-confirmed todo events in transcript order, within one run.
 * Calls listed between transitions are temporal context, never proof of success. */
function replay(session: string, run: string, sequence: Source[]): RunPlan | undefined {
  let steps = new Map<string, WorkStep>()
  let active: WorkStep | undefined
  let completeList = false
  for (const source of sequence) {
    const b = source.block
    if (!events.has(b.name)) {
      if (active) active.calls.push(call(source))
      continue
    }
    const data = result(b)
    if ((data?.session_id && data.session_id !== session) ||
        (b.input?.session_id && b.input.session_id !== session)) continue
    if (!data) {
      // A clipped mutation may have changed the active step.
      if (b.name !== 'todo_list' && b.status !== 'error') { active = undefined; completeList = false }
      continue
    }
    const event = call(source)
    if (b.name === 'todo_list' || b.name === 'todo_set') {
      if (!Array.isArray(data.todos)) continue
      const next = new Map<string, WorkStep>()
      for (const item of data.todos) {
        const s = step(item, event, fields(item) ? steps.get(String(item.id)) : undefined)
        if (s) next.set(s.id, s)
      }
      if (next.size !== data.todos.length) continue
      steps = next
      completeList = true
    } else if (b.name === 'todo_remove') {
      if (typeof data.removed_id === 'string') steps.delete(data.removed_id)
    } else {
      const row = data.todo
      if (!fields(row)) continue
      const s = step(row, event, steps.get(String(row.id)))
      if (!s || (b.input?.todo_id && b.input.todo_id !== s.id)) continue
      if (!steps.has(s.id) && b.name === 'todo_update_status') completeList = false
      if (s.status === 'in_progress' && active && active.id !== s.id) active.status = 'pending'
      steps.set(s.id, s)
    }
    const current = [...steps.values()].filter(s => s.status === 'in_progress')
    if (current.length > 1) return
    active = current[0]
  }
  return steps.size ? { run, steps: [...steps.values()], completeList } : undefined
}

export function planHistory(messages: ChatMessage[]) {
  const groups = new Map<string, Map<string, Source>>()
  for (const message of messages) {
    if (message.role !== 'assistant' || !message.run_id || !message.id) continue
    const group = groups.get(message.run_id) ?? new Map<string, Source>()
    for (const b of message.content) {
      if (b?.type !== 'tool_use' || !b.id) continue
      const key = evidenceKey(b.id, b.roundKey)
      if (b.status === 'done' || group.get(key)?.block.status !== 'done') {
        group.set(key, { block: b, message: message.id })
      }
    }
    if (group.size) groups.set(message.run_id, group)
  }
  return groups
}

export function workPlans(session: string, history: ReturnType<typeof planHistory>, live?: { id: string; blocks: ContentBlock[] }) {
  const groups = new Map(history)
  if (live?.id) {
    const group = new Map(groups.get(live.id))
    for (const b of live.blocks) {
      if (b?.type !== 'tool_use' || !b.id) continue
      const key = evidenceKey(b.id, b.roundKey)
      if (group.get(key)?.block.status === 'done') continue
      group.set(key, { block: b })
    }
    groups.delete(live.id)
    groups.set(live.id, group)
  }
  const plans: RunPlan[] = []
  for (const [run, group] of groups) {
    const plan = replay(session, run, [...group.values()])
    if (plan) plans.push(plan)
  }
  return plans.reverse()
}
