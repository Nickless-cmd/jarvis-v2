import { initialStreamState, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

it('places a scoped registered card and rejects foreign or malformed events', () => {
  const state = { ...initialStreamState(), activeRunId: 'run', status: 'working' as const }
  const payload = { run_id: 'run', index: 2, id: 'card-' + 'a'.repeat(32), name: 'list_my_routines', result: 'Daglig plan — active' }
  const event = { type: 'system_event', kind: 'registered_tool_card', payload } as StreamEvent
  const result = streamReducer(state, event)
  expect(result.blocks[2]).toMatchObject({ type: 'tool_use', id: payload.id, name: payload.name, status: 'done', result: payload.result })
  expect(streamReducer(result, event)).toEqual(result)
  expect(streamReducer(state, { type: 'system_event', kind: 'registered_tool_card', payload: { ...payload, run_id: 'other' } } as StreamEvent)).toBe(state)
  expect(streamReducer(state, { type: 'system_event', kind: 'registered_tool_card', payload: { ...payload, name: 'bash' } } as StreamEvent)).toBe(state)
})
