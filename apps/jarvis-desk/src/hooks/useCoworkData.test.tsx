import { describe, it, expect, vi } from 'vitest'
import { renderHook, waitFor } from '@testing-library/react'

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
