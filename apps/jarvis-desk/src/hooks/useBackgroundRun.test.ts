import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { getActiveRunSessions, type ActiveRunSession } from '../lib/api'
import type { ComposerSendOpts } from '../components/shell/Composer'
import { useBackgroundRun } from './useBackgroundRun'
import { useSendeKoe } from './useSendeKoe'

vi.mock('../lib/api', () => ({ getActiveRunSessions: vi.fn() }))

const poll = vi.mocked(getActiveRunSessions)
const cfg = { apiBaseUrl: 'http://local', authToken: 'test' }
const idle: { status: string; activeRunId: string | null } = { status: 'idle', activeRunId: null }
const refresh = vi.fn(async () => {})
const always = () => true
const run = (id: string, session = 'one') => [{ session_id: session, run_id: id, status: 'working' }]
const tick = (ms = 1500) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

beforeEach(() => {
  vi.useFakeTimers()
  poll.mockReset().mockResolvedValue([])
  refresh.mockClear()
})
afterEach(() => { vi.useRealTimers() })

it('keeps the subscription during a short gap and ignores older polls after a new run', async () => {
  let finish!: (runs: ActiveRunSession[]) => void
  poll.mockResolvedValueOnce(run('first'))
    .mockResolvedValueOnce([])
    .mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    .mockResolvedValueOnce(run('next'))
  const { result } = renderHook(() => useBackgroundRun(cfg, 'one', idle, refresh, always))
  await tick(0)
  expect(result.current.bgRunId).toBe('first')
  await tick()
  expect(result.current.bgRunId).toBe('first')
  await tick(3000)
  expect(result.current.steerRunId).toBe('next')
  await act(async () => { finish(run('first')) })
  expect(result.current.bgRunId).toBe('next')
  await tick(4500)
  expect(result.current.busy).toBe(true)
  await tick()
  expect(result.current).toEqual({ busy: false, bgActive: false, steerRunId: null, bgRunId: null })
})

it('does not follow a stale session or refresh it after switching sessions', async () => {
  let finish!: (runs: ActiveRunSession[]) => void
  poll.mockResolvedValueOnce(run('one-A')).mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const { result, rerender } = renderHook((sid: string) => useBackgroundRun(cfg, sid, idle, refresh, always),
    { initialProps: 'one' })
  await tick(0)
  expect(result.current.bgRunId).toBe('one-A')
  await tick()
  rerender('two')
  expect(result.current.busy).toBe(false)
  refresh.mockClear()
  await act(async () => { finish(run('one-B')) })
  expect(result.current.steerRunId).toBeNull()
  expect(refresh).not.toHaveBeenCalled()
})

it.each(['working', 'reconnecting', 'hung'])('a local %s send always owns queue and stop', async status => {
  poll.mockResolvedValue(run('background'))
  const { result, rerender } = renderHook(
    (stream: { status: string; activeRunId: string | null }) => useBackgroundRun(cfg, 'one', stream, refresh, always),
    { initialProps: idle },
  )
  await tick(0)
  expect(result.current.bgRunId).toBe('background')
  rerender({ status, activeRunId: 'mine' })
  await tick(7500)
  expect(result.current).toEqual({ busy: true, bgActive: false, bgRunId: null, steerRunId: 'mine' })
  poll.mockResolvedValue(run('mine'))
  rerender({ status: 'done', activeRunId: 'mine' })
  await tick(0)
  expect(result.current.busy).toBe(false)
  expect(result.current.steerRunId).toBeNull()
})

it('queues a send across a lost follow and submits the text exactly once after confirmed idle', async () => {
  const send = vi.fn()
  poll.mockResolvedValueOnce(run('wake'))
  const { result } = renderHook(() => {
    const { busy } = useBackgroundRun(cfg, 'one', idle, refresh, always)
    return useSendeKoe({ arbejder: busy, sessionId: 'one', online: true, send })
  })
  await tick(0)
  const opts: ComposerSendOpts = { planMode: false, permission: 'ask', attachments: [], model: 'm', providerChoice: '', thinkingMode: 'fast' }
  act(() => result.current.sendEllerKoe('Min næste besked', opts))
  poll.mockRejectedValue(new Error('offline'))
  await tick(7500)
  expect(send).not.toHaveBeenCalled()
  expect(result.current.items[0]?.text).toBe('Min næste besked')
  poll.mockResolvedValue([])
  await tick()
  expect(send).toHaveBeenCalledWith('Min næste besked', opts)
  expect(result.current.items).toHaveLength(0)
  await tick(4500)
  expect(send).toHaveBeenCalledOnce()
})
