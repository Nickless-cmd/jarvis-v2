import { renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { usePacingWorkLine } from './usePacingWorkLine'

describe('usePacingWorkLine', () => {
  it('viser linjen når syntesen ikke skrives', () => {
    const { result } = renderHook(() => usePacingWorkLine(false))
    expect(result.current).toBe(false)
  })

  it('skjuler linjen i samme frame som syntesen begynder at skrive', () => {
    // Ingen tærskel: signalet ER livscyklussen (Bjørn 28/11-2026). Går der
    // 500 eller 1.500 ms mellem to deltas, må linjen ikke fades ind midt i
    // syntesen — derfor er der ingen timer at vente på, hverken ind eller ud.
    const { result, rerender } = renderHook(
      ({ skrives }) => usePacingWorkLine(skrives),
      { initialProps: { skrives: true } },
    )
    expect(result.current).toBe(true)
    rerender({ skrives: false })
    expect(result.current).toBe(false)
  })

  it('skifter straks — uanset hvor længe tilstanden har holdt', () => {
    // Den gamle symmetriske tærskel kunne ikke skelne en kort pause fra en
    // afsluttet syntese. Nu er der intet ur: tilstanden er signalet.
    const { result, rerender } = renderHook(
      ({ skrives }) => usePacingWorkLine(skrives),
      { initialProps: { skrives: true } },
    )
    expect(result.current).toBe(true)
    // «Paceren indhenter» — men syntesen kan stadig modtage deltas.
    rerender({ skrives: true })
    expect(result.current).toBe(true)
    rerender({ skrives: false })
    expect(result.current).toBe(false)
  })
})
