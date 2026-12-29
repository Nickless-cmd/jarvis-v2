import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { StreamEvent } from '../lib/sseProtocol'
import { usePassiveFollow } from './usePassiveFollow'
import { useSteerTarget } from './useSteerTarget'

const cfg = { apiBaseUrl: 'https://desk.invalid', authToken: null }
const tool = { type: 'content_block_start', index: 0,
  content_block: { type: 'tool_use', name: 'read', id: 'tool-1', input: {} } }
const ask = { ...tool, index: 1, content_block: { ...tool.content_block, name: 'pause_and_ask', id: 'q' } }
const delta = { type: 'content_block_delta', index: 2, delta: { type: 'text_delta', text: 'Hej' } }
const frames = (events: unknown[], id = 'a') => new Response(
  events.map(ev => 'data: ' + JSON.stringify(ev) + '\n\n').join(''),
  { headers: { 'x-run-id': id } },
)
const error = () => new Response(null, { status: 500 })
const get = vi.fn<typeof fetch>()
const paths = () => get.mock.calls.map(([url]) => new URL(String(url)).searchParams.get('from_idx'))
const advance = (n: number) => act(async () => { await vi.advanceTimersByTimeAsync(n) })

function mount(run: string | null = 'a') {
  const events: StreamEvent[] = []
  const end = vi.fn()
  const hook = renderHook(({ session, run, active }) => {
    const steer = useSteerTarget(session, active, run, run, run)
    usePassiveFollow(cfg, session, active, run, steer.beginFollow, e => events.push(e), end)
    return steer
  }, { initialProps: { session: 's', run, active: true } })
  return { ...hook, events, end }
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('fetch', get.mockReset().mockImplementation(async () => error()))
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('preserves the server cursor across the inner and outer retry without duplicating a call', async () => {
  get.mockResolvedValueOnce(frames([tool, { type: 'ping' }, { type: 'system_event', kind: 'relay_gap', payload: { resume_idx: 12 } }]))
    .mockResolvedValueOnce(error()).mockResolvedValueOnce(frames([delta]))
  const { events, result, unmount } = mount()
  await advance(250)
  expect(result.current.steerRunId).toBeNull()
  await advance(1000)
  expect(paths()).toEqual(['0', '12', '12'])
  expect(events.filter(e => e.type === 'content_block_start')).toEqual([tool])
  expect(events.at(-1)).toEqual(delta)
  expect(result.current.steerRunId).toBe('a')
  unmount()
  await advance(5000)
  expect(get).toHaveBeenCalledTimes(3)
})

it('rebinds the question only on receiving it again, without dispatching replayed blocks', async () => {
  get.mockResolvedValueOnce(frames([tool, ask, delta])).mockResolvedValueOnce(error())
    .mockResolvedValueOnce(frames([ask, delta]))
  const { events, result, unmount } = mount()
  await advance(0)
  expect(result.current.followAskId).toBe('q')
  await advance(250)
  expect(result.current.followAskId).toBeUndefined()
  await advance(1000)
  expect(paths()).toEqual(['0', '3', '1'])
  expect(result.current.followAskId).toBe('q')
  expect(events.slice(1)).toEqual([tool, ask, delta])
  unmount()
})

it('bounds retries even if the same question keeps being replayed', async () => {
  for (let i = 0; i < 7; i++) get.mockResolvedValueOnce(frames([ask])).mockResolvedValueOnce(error())
  const { events, end } = mount()
  await advance(12000)
  expect(get).toHaveBeenCalledTimes(12)
  expect(end).toHaveBeenLastCalledWith('error', true)
  expect(events.slice(1)).toEqual([ask])
})

it('rejects a foreign run header while resuming and waits for reconciliation', async () => {
  get.mockResolvedValueOnce(frames([tool])).mockResolvedValueOnce(error())
    .mockResolvedValueOnce(frames([ask], 'foreign'))
  const { events, end, result } = mount()
  await advance(10000)
  expect(paths()).toEqual(['0', '1', '1'])
  expect(end).toHaveBeenLastCalledWith('reconcile', false)
  expect(events.slice(1)).toEqual([tool])
  expect(result.current.followAskId).toBeUndefined()
})

it('cancels the retry on session change and restarts the next run from zero', async () => {
  get.mockResolvedValueOnce(frames([tool])).mockResolvedValueOnce(error())
    .mockResolvedValueOnce(frames([{ type: 'message_stop' }], 'b'))
  const { rerender, end } = mount()
  await advance(250)
  rerender({ session: 'new', run: 'b', active: true })
  await advance(10000)
  expect(paths()).toEqual(['0', '1', '0'])
  expect(String(get.mock.calls[2]?.[0])).toContain('/runs/b/subscribe')
  expect(end).toHaveBeenLastCalledWith('terminal', false)
})

it('reopens the session route when polling never confirmed a run', async () => {
  get.mockResolvedValueOnce(frames([tool])).mockResolvedValueOnce(error())
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  const { end } = mount(null)
  await advance(5000)
  expect(paths()).toEqual([null, '1', null])
  expect(String(get.mock.calls[2]?.[0])).toContain('/sessions/s/live')
  expect(end).toHaveBeenLastCalledWith('idle', false)
})

it('does not resume across a conflicting session within the stream', async () => {
  get.mockResolvedValueOnce(frames([tool, { type: 'message_start', message: { id: 'a', session_id: 'other' } }, ask]))
    .mockResolvedValueOnce(error())
  const { events, result, end } = mount()
  await advance(8000)
  expect(end).toHaveBeenLastCalledWith('reconcile', false)
  expect(events.slice(1)).toEqual([tool])
  expect(result.current.followAskId).toBeUndefined()
  expect(get).toHaveBeenCalledTimes(2)
})

it('cancels the scheduled reconnect when a local send takes over', async () => {
  get.mockResolvedValueOnce(frames([tool])).mockResolvedValueOnce(error())
  const { rerender } = mount()
  await advance(250)
  rerender({ session: 's', run: 'a', active: false })
  await advance(5000)
  expect(get).toHaveBeenCalledTimes(2)
})
