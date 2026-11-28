import { expect, it } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import { answerRoundTimeline } from './answerRoundTimeline'

it('keeps immutable content identity when a late run ID, replay or earlier block arrives', () => {
  let state = initialStreamState()
  state = streamReducer(state, { type: 'content_block_start', index: 2,
    content_block: { type: 'text', text: 'Answer', phase: 'final_answer' } })
  const first = state.blocks[2]
  expect(first?.type === 'text' && first.blokId).toBeTruthy()
  const identity = first?.type === 'text' ? first.blokId : undefined
  const key = answerRoundTimeline(state.blocks.filter(Boolean))[0]!.key
  state = streamReducer(state, { type: 'system_event', kind: 'run', payload: { run_id: 'late-id' } })
  state = streamReducer(state, { type: 'content_block_start', index: 2,
    content_block: { type: 'text', text: 'Answer', phase: 'final_answer' } })
  state = streamReducer(state, { type: 'content_block_start', index: 0,
    content_block: { type: 'text', text: 'Earlier', phase: 'final_answer' } })
  expect(state.blocks[2]).toMatchObject({ blokId: identity })
  expect(answerRoundTimeline(state.blocks.filter(Boolean)).at(-1)!.key).toBe(key)
  expect(state.blocks[0]).not.toMatchObject({ blokId: identity })
})

it.each([['recovering', 'reconnecting'], ['failed', 'error'], ['cancelled', 'interrupted']] as const)(
  'keeps authoritative %s outcome through message_stop', (reason, expected) => {
    let state = { ...initialStreamState(), status: 'working' as const, activeRunId: 'r' }
    state = streamReducer(state, { type: 'content_block_start', index: 0,
      content_block: { type: 'tool_use', id: 'pending', name: 'bash', input: {} } }) as typeof state
    state = streamReducer(state, { type: 'message_delta', delta: { stop_reason: reason },
      usage: { input_tokens: 0, output_tokens: 0, cache_hit_tokens: 0, cache_miss_tokens: 0 } }) as typeof state
    const stopped = streamReducer(state, { type: 'message_stop' })
    expect(stopped.status).toBe(expected)
    expect(stopped.blocks[0]).toMatchObject({ id: 'pending', status: 'running' })
    if (reason === 'recovering') expect(stopped.turSlut).toBeNull()
  },
)
