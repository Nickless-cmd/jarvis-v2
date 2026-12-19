import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { getMcRuns } from '../lib/missionControlApi'
import { useMissionControl } from './useMissionControl'
vi.mock('../lib/workEvents', () => ({ subscribeWorkRefresh: vi.fn(() => () => {}) }))
vi.mock('../lib/missionControlApi', () => ({
  getMcRuns: vi.fn(), getMcAgents: vi.fn().mockResolvedValue({ agents: [] }),
  getMcScheduledTasks: vi.fn().mockResolvedValue([]), getMcOverviewSafe: vi.fn().mockResolvedValue(null),
}))
describe('Mission Control identitet', () => {
  it('genhenter efter en ændring under en igangværende læsning', async () => {
    let finish!: (x: never) => void
    const old = new Promise<never>((resolve) => { finish = resolve })
    vi.mocked(getMcRuns).mockReset().mockReturnValueOnce(old).mockResolvedValueOnce({recent_runs:[{run_id:'ny'}],summary:{failed_count:0}} as never)
    const { result } = renderHook(() => useMissionControl({apiBaseUrl:'http://x',authToken:'t'}, true))
    act(() => { void result.current.refresh() })
    await act(async () => { finish({recent_runs:[],summary:{failed_count:0}} as never); await old })
    await waitFor(() => expect(result.current.runs[0]?.run_id).toBe('ny'))
  })
  it('afviser forsinkede svar fra den forrige identitet', async () => {
    let finish!: (x: never) => void
    const old = new Promise<never>((resolve) => { finish = resolve })
    vi.mocked(getMcRuns).mockReturnValueOnce(old).mockResolvedValueOnce({ recent_runs:[{run_id:'ny'}], summary:{failed_count:0} } as never)
    const { result, rerender } = renderHook(({ token }) => useMissionControl({apiBaseUrl:'http://x', authToken:token}, true), { initialProps: {token:'old'} })
    rerender({ token:'new' })
    await waitFor(() => expect(result.current.runs[0]?.run_id).toBe('ny'))
    await act(async () => { finish({recent_runs:[{run_id:'gammel'}],summary:{failed_count:0}} as never); await old })
    expect(result.current.runs[0]?.run_id).toBe('ny')
  })
})
