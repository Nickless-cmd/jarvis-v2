import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'
import { projectRounds } from './roundPresentation'

const event = (kind: string, payload: Record<string, unknown>): StreamEvent =>
  ({ type: 'system_event', kind, payload: { run_id: 'r1', ...payload } })
const start: StreamEvent = { type: 'message_start', message: {
  id: 'r1', model: 'test', provider: 'test', lane: 'chat', session_id: 's',
  usage: { input_tokens: 0, output_tokens: 0 },
} }

describe('independent content, round and terminal delivery boundaries', () => {
  it('creates the terminal content slot before any following frame can paint', () => {
    let state = streamReducer(initialStreamState(), start)
    state = streamReducer(state, { type: 'content_block_start', index: 0,
      // Runtime-prosa bærer sin runde; en heuristisk final_answer-fase på den er ikke en levering.
      content_block: { type: 'text', text: 'An earlier partial answer', phase: 'final_answer', round_key: 'r1:round:0' } })
    state = streamReducer(state, event('final_answer_start', { content_index: 1 }))
    expect(state.finalAnswerStarted).toBe(true)
    expect(projectRounds({ blocks: state.blocks, phase: 'working' }).answerStarted).toBe(false)
    state = streamReducer(state, { type: 'content_block_start', index: 1,
      content_block: { type: 'text', text: 'F', phase: 'final_answer', delivery: 'terminal', round_key: 'r1:round:1' } })
    expect(projectRounds({ blocks: state.blocks, phase: 'working' }).answerStarted).toBe(true)
  })
  it('streams explicit answer segments without declaring terminal delivery', () => {
    let state = streamReducer(initialStreamState(), start)
    for (const [index, text] of ['Answer A', 'Answer B', 'Answer C'].entries()) {
      state = streamReducer(state, { type: 'content_block_start', index: index * 2,
        content_block: { type: 'text', phase: 'final_answer', text } })
      expect(state.finalAnswerStarted).toBe(false)
      expect(state.svarLaast).toBe(true)
      state = streamReducer(state, { type: 'content_block_start', index: index * 2 + 1,
        content_block: { type: 'tool_use', id: `t${index}`, name: 'bash', input: {} } })
      state = streamReducer(state, event('round_complete', { tool_use_ids: [`t${index}`] }))
      expect(state.finalAnswerStarted).toBe(false)
    }
    state = streamReducer(state, event('final_answer_start', {}))
    expect(state.finalAnswerStarted).toBe(true)
    state = streamReducer(state, event('text_phase_update', { index: 0, phase: 'commentary' }))
    expect(state.finalAnswerStarted).toBe(true)
  })

  it('projects round completion by tool identity, independently of tool status and replay', () => {
    let state = streamReducer(initialStreamState(), start)
    state = streamReducer(state, { type: 'content_block_start', index: 0,
      content_block: { type: 'tool_use', id: 'a', name: 'bash', input: {} } })
    state = streamReducer(state, { type: 'content_block_start', index: 1,
      content_block: { type: 'tool_use', id: 'b', name: 'bash', input: {} } })
    const before = state
    expect(streamReducer(state, event('round_complete', { run_id: 'old', tool_use_ids: ['a'] }))).toBe(before)
    state = streamReducer(state, event('round_complete', { tool_use_ids: ['a', 'b'] }))
    expect(state.blocks).toEqual(expect.arrayContaining([
      expect.objectContaining({ id: 'a', roundComplete: true, status: 'running' }),
      expect.objectContaining({ id: 'b', roundComplete: true, status: 'running' }),
    ]))
    expect(streamReducer(state, event('round_complete', { tool_use_ids: ['a', 'b'] }))).toBe(state)
  })
})
