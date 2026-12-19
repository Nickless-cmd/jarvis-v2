import { describe, it, expect, vi } from 'vitest'
import { act, renderHook, waitFor } from '@testing-library/react'

vi.mock('../lib/workEvents', () => ({ subscribeWorkRefresh: vi.fn(() => () => {}) }))

vi.mock('../lib/coworkApi', () => ({
  getCoworkQueue: vi.fn().mockResolvedValue([{ id: 'x', kind: 'initiative', title: 'T', detail: '', source: 'initiative' }]),
  getCoworkPlans: vi.fn().mockResolvedValue([]),
  getCoworkTodos: vi.fn().mockResolvedValue([{ id: 't1', content: 'x', status: 'pending' }]),
  getCoworkChannels: vi.fn().mockResolvedValue([{ name: 'discord', online: true, unread: 1 }]),
  resolveQueueItem: vi.fn().mockResolvedValue(undefined),
  getShareGuard: vi.fn().mockResolvedValue([]),
  resolveShareGuard: vi.fn().mockResolvedValue(undefined),
  getCoworkAgents: vi.fn().mockResolvedValue([]),
}))

import { useCoworkData } from './useCoworkData'
import { getCoworkQueue } from '../lib/coworkApi'

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }

describe('useCoworkData', () => {
  it('henter ikke Mission Control-data når siden ikke er aktiv, men henter ved aktivering', async () => {
    vi.mocked(getCoworkQueue).mockClear()
    const { rerender } = renderHook(({ enabled }) => useCoworkData(cfg, true, enabled), { initialProps: { enabled: false } })
    expect(getCoworkQueue).not.toHaveBeenCalled()
    rerender({ enabled: true })
    await waitFor(() => expect(getCoworkQueue).toHaveBeenCalledTimes(1))
  })
  it('viser aldrig et forsinket svar fra en tidligere serveridentitet', async () => {
    let finishOld!: (value: never[]) => void
    const old = new Promise<never[]>((resolve) => { finishOld = resolve })
    vi.mocked(getCoworkQueue).mockImplementationOnce(() => old).mockResolvedValueOnce([{ id:'new', kind:'initiative', title:'ny', detail:'', source:'initiative' }])
    const { result, rerender } = renderHook(({ token }) => useCoworkData({ ...cfg, authToken: token }, true), { initialProps: { token: 'old' } })
    rerender({ token: 'new' })
    await waitFor(() => expect(result.current.queue[0]?.id).toBe('new'))
    await act(async () => { finishOld([{ id:'old', kind:'initiative', title:'gammel', detail:'', source:'initiative' }] as never[]); await old })
    expect(result.current.queue[0]?.id).toBe('new')
  })
  it('sender højst fem læserunder på ét minut uden hændelser', async () => {
    vi.useFakeTimers()
    vi.mocked(getCoworkQueue).mockClear()
    const { unmount } = renderHook(() => useCoworkData(cfg, true))
    await act(async () => { await Promise.resolve(); await Promise.resolve() })
    for (let i=0; i<4; i++) await act(async () => { await vi.advanceTimersByTimeAsync(15_000) })
    expect(getCoworkQueue).toHaveBeenCalledTimes(5)
    unmount(); vi.useRealTimers()
  })
  it('genhenter efter en handling under en igangværende læsning', async () => {
    let finish!: (value: never[]) => void
    const pending = new Promise<never[]>((resolve) => { finish = resolve })
    vi.mocked(getCoworkQueue).mockReset().mockReturnValueOnce(pending).mockResolvedValue([{id:'ny',kind:'initiative',title:'ny',detail:'',source:'initiative'}])
    const {result} = renderHook(() => useCoworkData(cfg, true))
    act(() => { void result.current.refresh() })
    await act(async () => { finish([]); await pending })
    await waitFor(() => expect(result.current.queue[0]?.id).toBe('ny'))
  })
  it('henter queue+plans (+channels for owner)', async () => {
    const { result } = renderHook(() => useCoworkData(cfg, true))
    await waitFor(() => expect(result.current.queue.length).toBe(1))
    await waitFor(() => expect(result.current.channels.length).toBe(1))
  })
  it('springer channels over for member', async () => {
    const { result } = renderHook(() => useCoworkData(cfg, false))
    await waitFor(() => expect(result.current.queue.length).toBe(1))
    expect(result.current.channels.length).toBe(0)
  })
})
