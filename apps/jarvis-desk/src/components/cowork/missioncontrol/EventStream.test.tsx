import { act, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { EventStream } from './EventStream'
import { getMcEvents } from '../../../lib/missionControlApi'
import { subscribeWorkRefresh } from '../../../lib/workEvents'
vi.mock('../../../lib/workEvents', () => ({ subscribeWorkRefresh: vi.fn(() => () => {}) }))
vi.mock('../../../lib/missionControlApi', () => ({ getMcEvents: vi.fn() }))
describe('Hændelseslisten', () => {
  it('genhenter efter en relevant hændelse og henter ikke to gange samtidig', async () => {
    let resolve!: (items: never[]) => void
    const first = new Promise<never[]>((done) => { resolve = done })
    vi.mocked(getMcEvents).mockReturnValueOnce(first).mockResolvedValue([{id:2,kind:'runtime.done',family:'runtime'}])
    const cfg={apiBaseUrl:'http://x',authToken:'t'}
    render(<EventStream config={cfg} />)
    expect(getMcEvents).toHaveBeenCalledTimes(1)
    const refresh = vi.mocked(subscribeWorkRefresh).mock.calls[0]![1]
    act(() => refresh()); expect(getMcEvents).toHaveBeenCalledTimes(1)
    await act(async () => { resolve([]); await first })
    await waitFor(() => expect(screen.getByText('runtime.done')).toBeTruthy())
    expect(getMcEvents).toHaveBeenCalledTimes(2)
  })
})
