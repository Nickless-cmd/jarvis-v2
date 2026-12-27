import { act, renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { MessageStartEvent, SystemEvent } from '../lib/sseProtocol'
import { useSteerTarget } from './useSteerTarget'

const start = (id: string, session_id: string | null = 'a'): MessageStartEvent => ({
  type: 'message_start', message: { id, session_id, model:'m', provider:'p', lane:'l',
    origin:'wakeup', usage:{input_tokens:0,output_tokens:0} },
})
const run = (run_id: string): SystemEvent => ({type:'system_event', kind:'run', payload:{run_id}})

it('binds a delayed id only within a matching follow, including on reconnect', () => {
  const {result,rerender} = renderHook((session: string) => useSteerTarget(session, true, null, null, 'w'), {initialProps:'a'})
  const follow = result.current.beginFollow()
  expect(result.current.steerRunId).toBeNull()
  act(() => { follow(start('')); follow(run('w')) })
  expect(result.current.steerRunId).toBe('w')
  act(() => { follow(null) })
  expect(result.current.steerRunId).toBeNull()
  const resume = result.current.beginFollow()
  act(() => { resume(run('w')) })
  expect(result.current.steerRunId).toBeNull()
  act(() => { resume(run('w'), 'w') })
  expect(result.current.steerRunId).toBe('w')
  act(() => { resume({type:'message_stop'}) })
  expect(result.current.steerRunId).toBeNull()
  act(() => { result.current.beginFollow()(start('w')) })
  rerender('b')
  expect(result.current.steerRunId).toBeNull()
})

it('rejects conflicting events, skipped runs, and foreign sessions even with a known poll', () => {
  const {result} = renderHook(() => useSteerTarget('a', true, 'w', 'w', null))
  const follow = result.current.beginFollow()
  expect(result.current.steerRunId).toBe('w')
  for (const [id, sid, header] of [['w','b','w'], ['w','a','other'], ['other','a',''], ['skipped','a','']]) {
    act(() => {
      expect(follow(start(id!, sid), header)).toBe(false)
      expect(follow(run('w'))).toBe(false)
    })
    expect(result.current.steerRunId).toBeNull()
  }
  act(() => { follow(start('w')) })
  expect(result.current.steerRunId).toBe('w')
})

it('keeps the active manual turn ahead of any passive snapshot', () => {
  const {result} = renderHook(() => useSteerTarget('a', false, null, 'manual', 'old'))
  expect(result.current.steerRunId).toBe('manual')
})

it('requires a question on the current bound subscription, never a retained or unbound block', () => {
  const {result, rerender} = renderHook((session: string) =>
    useSteerTarget(session, true, null, null, 'w'), { initialProps: 'a' })
  const ask = { type: 'content_block_start', index: 0, content_block: {
    type: 'tool_use', name: 'pause_and_ask', id: 'question', input: {},
  } } as const
  const follow = result.current.beginFollow()
  act(() => { follow(start('')); follow(ask); follow(run('w')) })
  expect(result.current.steerRunId).toBe('w')
  expect(result.current.followAskId).toBeUndefined()
  act(() => { follow(ask) })
  expect(result.current.followAskId).toBe('question')
  act(() => { follow(null) })
  expect(result.current.followAskId).toBeUndefined()
  const resume = result.current.beginFollow()
  act(() => { resume(start('w')) })
  expect(result.current.followAskId).toBeUndefined()
  act(() => { resume(ask) })
  expect(result.current.followAskId).toBe('question')
  rerender('b')
  expect(result.current.followAskId).toBeUndefined()
})

it('rejects a question when a follow header contradicts the polled run', () => {
  const {result} = renderHook(() => useSteerTarget('a', true, 'w', 'w', 'w'))
  const follow = result.current.beginFollow()
  act(() => {
    follow({ type: 'content_block_start', index: 0, content_block: {
      type: 'tool_use', name: 'pause_and_ask', id: 'foreign', input: {},
    } }, 'other')
  })
  expect(result.current.followAskId).toBeUndefined()
  expect(result.current.steerRunId).toBeNull()
})
