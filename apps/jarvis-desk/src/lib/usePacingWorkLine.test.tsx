import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { usePacingWorkLine } from './usePacingWorkLine'

describe('usePacingWorkLine', () => {
  afterEach(() => vi.useRealTimers())

  it('lader korte synteser passere uden blink', () => {
    vi.useFakeTimers()
    const { result, rerender } = renderHook(
      ({ pacing }) => usePacingWorkLine(pacing, 'run-1'),
      { initialProps: { pacing: true } },
    )
    act(() => vi.advanceTimersByTime(419))
    expect(result.current).toBe(false)
    rerender({ pacing: false })
    act(() => vi.advanceTimersByTime(1))
    expect(result.current).toBe(false)
  })

  it('skjuler efter tærsklen og viser først når pacen har holdt op', () => {
    // Kontrakten er Bjørns (28/11-2026): «den skal fade ud når syntesen paces
    // og fade ind når pacen er slut». Under delta-ankomst indhenter paceren i
    // pausen MELLEM to deltas — det er ikke «pacen er slut». Derfor må
    // tilbagevisningen kræve at pacingen har holdt sig væk i tærsklen, præcis
    // som skjulningen gør. Testen her låser BEGGE kanter.
    vi.useFakeTimers()
    const { result, rerender } = renderHook(
      ({ pacing }) => usePacingWorkLine(pacing, 'run-1'),
      { initialProps: { pacing: true } },
    )
    act(() => vi.advanceTimersByTime(420))
    expect(result.current).toBe(true)
    // Catch-up midt i syntesen: skiftet er kortere end tærsklen.
    rerender({ pacing: false })
    act(() => vi.advanceTimersByTime(419))
    expect(result.current).toBe(true)
    // Næste delta nulstiller tællingen — linjen bliver skjult.
    rerender({ pacing: true })
    act(() => vi.advanceTimersByTime(419))
    expect(result.current).toBe(true)
    // Pacen er faktisk slut: efter tærsklen vender linjen tilbage.
    rerender({ pacing: false })
    act(() => vi.advanceTimersByTime(420))
    expect(result.current).toBe(false)
  })
})
