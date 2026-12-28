import { foldToolResults } from './foldToolResults'
import { expect, it } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const key = 'run:round:1'
const start: StreamEvent = {
  type: 'content_block_start', index: 0,
  content_block: { type: 'tool_use', name: 'run_code', id: 'batch', input: {}, round_key: key },
}
const base = streamReducer({ ...initialStreamState(), activeRunId: 'run', status: 'working', aktuelRunde: key }, start)
const event = (seq: number, patch: Record<string, unknown> = {}): StreamEvent => ({
  type: 'system_event', kind: 'ptc_subcall', payload: {
    run_id: 'run', round_key: key, parent_tool_use_id: 'batch', tool_use_id: 'c' + seq, seq,
    status: 'running', tool: 'read_file', detail: 'Læser fil', arguments: 'private', result: 'private', ...patch,
  },
})

it('keeps three identical sequential observations on the parent without consuming block indexes', () => {
  let s = base
  for (const seq of [1, 2, 3]) {
    s = streamReducer(s, event(seq))
    expect(streamReducer(s, event(seq))).toBe(s)
    s = streamReducer(s, event(seq, { status: 'done', duration_ms: 0 }))
    expect(streamReducer(s, event(seq))).toBe(s)
    expect(streamReducer(s, event(seq, { status: 'error', duration_ms: 11 }))).toBe(s)
  }
  expect(s.blocks).toHaveLength(1)
  expect(JSON.stringify(s.blocks)).not.toContain('private')
  expect(s.blocks[0]).toMatchObject({ ptcChildren: [1, 2, 3].map(seq => ({
    id: 'c' + seq, seq, status: 'done', durationMs: 0,
  })) })
  expect(streamReducer(s, start).blocks[0]).toMatchObject(s.blocks[0]!)
})

it('rejects unknown ancestry, stale, malformed, duplicate and colliding events', () => {
  for (const patch of [
    { run_id: 'other' }, { round_key: 'run:round:0' }, { parent_tool_use_id: 'foreign' },
    { tool_use_id: 'batch' }, { tool_use_id: '' }, { status: 'skipped' }, { seq: 0 },
    { status: 'done', duration_ms: -1 }, { status: 'done' }, { detail: 'x\ny' },
  ]) expect(streamReducer(base, event(1, patch))).toBe(base)
  const s = streamReducer(base, event(1))
  expect(streamReducer(s, event(2, { tool_use_id: 'c1' }))).toBe(s)
  expect(streamReducer(s, event(1, { tool_use_id: 'other' }))).toBe(s)
  const end = streamReducer(s, { type: 'system_event', kind: 'round_complete',
    payload: { run_id: 'run', round_key: key, tool_use_ids: ['batch'] } })
  expect(streamReducer(end, event(2))).toBe(end)
})

it('replaying the full wrapper neither duplicates streamed input nor revives a finished parent', () => {
  const input: StreamEvent = { type: 'content_block_delta', index: 0,
    delta: { type: 'input_json_delta', partial_json: '{"description":"Samler data"}' } }
  const done = [input, event(1), event(1, { status: 'done', duration_ms: 37 }), {
    type: 'system_event', kind: 'tool_result', payload: { tool_use_id: 'batch', status: 'ok', result: '{}' },
  } as StreamEvent].reduce(streamReducer, base)
  const replay = [start, input, { type: 'system_event', kind: 'working_step', payload: {
    run_id: 'run', round_key: key, tool_id: 'batch', status: 'running', detail: 'Samler data',
  } } as StreamEvent, event(1)].reduce(streamReducer, done)
  expect(replay.blocks).toEqual(done.blocks)
  expect(replay.workingStep).toBe(done.workingStep)
})

it('restores terminal observations once, only on the matching wrapper and round', () => {
  const parent = { type: 'tool_use', id: 'batch', name: 'run_code', round_key: key }
  const done = { tool_use_id: 'c1', seq: 1, tool: 'read_file', detail: 'Læser fil', status: 'done', duration_ms: 0 }
  const other = { ...done, seq: 2, tool_use_id: 'c2', status: 'unknown', duration_ms: 70 }
  const result = { type: 'tool_result', tool_use_id: 'batch', round_key: key, status: 'done',
    ptc_children: [other, { ...done, input: 'private', result: 'private' }, done, { ...done, status: 'error' },
      { ...done, seq: 3 }, { ...other, tool_use_id: 'c3' }, { ...done, seq: 4, tool_use_id: 'c4', status: 'running' },
      { ...done, seq: 5, tool_use_id: 'c5', duration_ms: -1 }, null, 'invalid'] }
  const restored = foldToolResults([parent, result, result])
  expect(restored).toHaveLength(1)
  expect(restored[0]).toMatchObject({ status: 'done', ptcChildren: [
    { id: 'c1', seq: 1, tool: 'read_file', detail: 'Læser fil', status: 'done', durationMs: 0 },
    { id: 'c2', seq: 2, tool: 'read_file', detail: 'Læser fil', status: 'unknown', durationMs: 70 },
  ] })
  expect(JSON.stringify(restored)).not.toContain('private')
  for (const blocks of [
    [{ ...parent, name: 'bash' }, result],
    [{ ...parent, round_key: '' }, { ...result, round_key: '' }],
    [parent, { ...result, round_key: 'run:round:0' }],
    [parent, { ...result, tool_use_id: 'other' }],
    [parent, { ...result, ptc_children: null, content: JSON.stringify(result) }],
    [{ ...parent, ptc_children: result.ptc_children }],
    [result],
  ]) expect(foldToolResults(blocks).some(b => b.type === 'tool_use' && b.ptcChildren)).toBe(false)
})

it.each(['bash', 'run_code', 'operator_bash', 'operator_run_code'])(
  'keeps a terminal %s without child observations closed through a partial replay', name => {
    const open = { type: 'content_block_start', index: 0,
      content_block: { type: 'tool_use', name, id: 'opaque', input: {}, round_key: key } } satisfies StreamEvent
    const input: StreamEvent = { type: 'content_block_delta', index: 0,
      delta: { type: 'input_json_delta', partial_json: '{"description":"Samler data"}' } }
    const step: StreamEvent = { type: 'system_event', kind: 'working_step', payload: {
      run_id: 'run', round_key: key, tool_id: 'opaque', status: 'running', detail: 'Samler data',
    } }
    const running = [open, input, step].reduce<typeof base>(streamReducer, {
      ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key,
    })
    const stop = { type: 'system_event', kind: 'round_complete', payload: {
      run_id: 'run', round_key: key, tool_use_ids: ['opaque'],
    } } satisfies StreamEvent
    // Round completion alone never supplies a successful result.
    const closed = streamReducer(running, stop)
    expect(closed.blocks[0]).toMatchObject({ status: 'running', roundComplete: true })
    expect([open, input, step].reduce(streamReducer, closed)).toEqual(closed)
    for (const status of ['error', 'done'] as const) {
      const complete = streamReducer(running, { type: 'system_event', kind: 'tool_result', payload: {
        tool_use_id: 'opaque', status, result: 'terminal',
      } })
      const newer = { ...complete, workingStep: 'Næste trin' }
      expect(newer.blocks[0]).toMatchObject({ status, result: 'terminal' })
      expect(streamReducer(newer, step)).toEqual(newer)
      expect([open, input, step].reduce(streamReducer, newer)).toEqual(newer)
      const ended = streamReducer(newer, stop)
      expect([open, input, step].reduce(streamReducer, ended)).toEqual(ended)
      const next = streamReducer(ended, { ...open, content_block: { ...open.content_block, id: 'new' } })
      expect(next.blocks[0]).toMatchObject({ status: 'running', id: 'new' })
      expect(next.blocks[0]).not.toHaveProperty('result')
    }
  })

it('accepts a reason only for terminal Bash errors, never from free text or unrelated tools', () => {
  for (const [tool, status, failure_reason] of [
    ['read_file', 'error', 'cancelled'], ['bash', 'error', 'expired'], ['bash', 'done', 'denied'],
    ['bash', 'unknown', 'cancelled'], ['bash', 'running', 'denied'], ['bash', 'error', undefined],
  ]) {
    const s = streamReducer(base, event(1, { tool, status, failure_reason, duration_ms: 17, detail: 'Afvist' }))
    const block = s.blocks[0]
    if (block?.type !== 'tool_use') throw Error('missing parent')
    expect(block.ptcChildren).toHaveLength(1)
    expect(block.ptcChildren![0]).not.toHaveProperty('failureReason')
  }
})
