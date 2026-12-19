import { describe, it, expect, vi } from 'vitest'
import { act, renderHook, waitFor } from '@testing-library/react'
import { usePollWhenVisible } from './usePollWhenVisible'

describe('usePollWhenVisible', () => {
  it('starter ikke overlappende kald mens et svar afventes', async () => {
    vi.useFakeTimers()
    const fetcher = vi.fn(() => new Promise<string>(() => {}))
    const { unmount } = renderHook(() => usePollWhenVisible(fetcher, 1000))
    await act(async () => { vi.advanceTimersByTime(3000) })
    expect(fetcher).toHaveBeenCalledTimes(1)
    unmount()
    vi.useRealTimers()
  })
  it('genhenter efter manuel opdatering uden overlappende kald', async () => {
    let complete!: (v:string) => void
    const pending = new Promise<string>((resolve) => { complete = resolve })
    const fetcher = vi.fn().mockReturnValueOnce(pending).mockResolvedValueOnce('ny')
    const { result } = renderHook(() => usePollWhenVisible(fetcher, 10_000))
    act(() => result.current.refresh())
    expect(fetcher).toHaveBeenCalledTimes(1)
    await act(async () => { complete('gammel'); await pending })
    await waitFor(() => expect(result.current.data).toBe('ny'))
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('sætter data selv når fetcher-identiteten skifter ved hver re-render (Bjørn-bug)', async () => {
    // Simulér forælder der re-renderer konstant (live-puls) → ny fetcher-closure hver gang.
    let calls = 0
    const { result, rerender } = renderHook(
      ({ n }) => usePollWhenVisible(async () => { calls++; return `data-${n}` }, 10_000, true),
      { initialProps: { n: 0 } },
    )
    // mange re-renders med NY fetcher hver gang (som den konstante puls gjorde)
    for (let i = 1; i <= 5; i++) rerender({ n: i })
    await waitFor(() => expect(result.current.data).not.toBeNull())
    // poll-cyklussen blev IKKE revet ned af re-renders → data sat (ikke evig "Henter")
    expect(String(result.current.data)).toMatch(/^data-/)
    expect(calls).toBeGreaterThanOrEqual(1)
  })

  it('viser hvornår sidste vellykkede svar blev hentet', async () => {
    const { result } = renderHook(() => usePollWhenVisible(async () => 'ok', 10_000))
    await waitFor(() => expect(result.current.data).toBe('ok'))
    expect(result.current.updatedAt).toEqual(expect.any(Number))
  })

  it('rydder gamle data og ignorerer sene svar ved skift af forbindelse', async () => {
    let finish!: (value: string) => void
    const oldRequest = new Promise<string>((resolve) => { finish = resolve })
    const { result, rerender } = renderHook(
      ({ identity }) => usePollWhenVisible(() => identity === 'old' ? oldRequest : Promise.resolve('ny'), 10_000, true, identity),
      { initialProps: { identity: 'old' } },
    )
    rerender({ identity: 'new' })
    await waitFor(() => expect(result.current.data).toBe('ny'))
    await act(async () => { finish('gammel'); await oldRequest })
    expect(result.current.data).toBe('ny')
  })

  it('enabled=false → ingen fetch', () => {
    const fetcher = vi.fn().mockResolvedValue('x')
    renderHook(() => usePollWhenVisible(fetcher, 10_000, false))
    expect(fetcher).not.toHaveBeenCalled()
  })
})
