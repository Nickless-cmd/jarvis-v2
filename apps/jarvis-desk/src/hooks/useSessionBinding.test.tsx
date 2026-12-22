/**
 * Krydssessions-fundet (22/12-2026): destinationen blev valgt ved levering, ikke ved oprettelse.
 *
 * Regression: (1) en besked køet i A flusher aldrig i B, men i A når man er tilbage;
 * (2) A's levende tur er usynlig i B — status, blokke og run-id ser LEDIGE ud.
 */
import { describe, it, expect, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useSendeKoe } from './useSendeKoe'
import { streamForSession } from './useStreamForSession'
import { initialStreamState } from '../lib/streamReducer'
import type { StreamContextValue } from '../contexts/StreamContext'

const opts = { attachments: [], permission: 'ask' } as never

describe('useSendeKoe · session-binding', () => {
  it('en besked køet i A sendes IKKE i B — og sendes i A når man er tilbage', () => {
    // MUTATION: lad `items` være `alle` (ingen filtrering) → B flusher A's besked → fejler.
    const send = vi.fn()
    const { result, rerender } = renderHook(
      (p: { sid: string; arbejder: boolean }) => useSendeKoe({ sessionId: p.sid, arbejder: p.arbejder, online: true, send }),
      { initialProps: { sid: 'A', arbejder: true } },
    )
    act(() => { result.current.sendEllerKoe('hej fra A', opts) })
    expect(result.current.items.map((i) => i.text)).toEqual(['hej fra A'])

    rerender({ sid: 'B', arbejder: false })          // skift til B, og B er ledig
    expect(send).not.toHaveBeenCalled()
    expect(result.current.items).toEqual([])         // køen i B viser ikke A's besked

    rerender({ sid: 'A', arbejder: false })          // tilbage i A, ledig
    expect(send).toHaveBeenCalledTimes(1)
    expect(send.mock.calls[0]![0]).toBe('hej fra A')
  })

  it('en besked køet i B hører til B og blandes ikke med A', () => {
    const send = vi.fn()
    const { result, rerender } = renderHook(
      (p: { sid: string }) => useSendeKoe({ sessionId: p.sid, arbejder: true, online: true, send }),
      { initialProps: { sid: 'A' } },
    )
    act(() => { result.current.sendEllerKoe('a1', opts) })
    rerender({ sid: 'B' })
    act(() => { result.current.sendEllerKoe('b1', opts) })
    expect(result.current.items.map((i) => i.text)).toEqual(['b1'])
    rerender({ sid: 'A' })
    expect(result.current.items.map((i) => i.text)).toEqual(['a1'])
  })

  it('flyt ombytter aldrig med en nabo fra en anden session', () => {
    const { result, rerender } = renderHook(
      (p: { sid: string }) => useSendeKoe({ sessionId: p.sid, arbejder: true, online: true, send: vi.fn() }),
      { initialProps: { sid: 'A' } },
    )
    act(() => { result.current.sendEllerKoe('a1', opts) })
    rerender({ sid: 'B' })
    act(() => { result.current.sendEllerKoe('b1', opts) })
    const id = result.current.items[0]!.id
    act(() => { result.current.flyt(id, -1) })       // b1 har ingen B-nabo foran sig
    rerender({ sid: 'A' })
    expect(result.current.items.map((i) => i.text)).toEqual(['a1'])
    rerender({ sid: 'B' })
    expect(result.current.items.map((i) => i.text)).toEqual(['b1'])
  })
})

describe('streamForSession', () => {
  const levende = (tur: string | null): StreamContextValue => ({
    ...(initialStreamState() as object),
    status: 'working', activeRunId: 'run-A', blocks: [{ type: 'text', text: 'A svarer' }],
    provisionalText: 'tok', workingSessionId: 'A', turSessionId: tur, send: vi.fn(),
  }) as unknown as StreamContextValue

  it.each([
    ['den anden session', 'B'],
    ['en ny samtale uden session', null],
  ])('A\'s levende tur er usynlig i %s', (_navn, vist) => {
    // MUTATION: returnér altid `stream` → status staar paa 'working' → fejler.
    const s = streamForSession(levende('A'), vist)
    expect(s.status).toBe('idle')
    expect(s.activeRunId).toBeNull()
    expect(s.blocks).toEqual([])
    expect(s.provisionalText).toBe('')
    expect(s.workingSessionId).toBeNull()
  })

  it('i den session turen hører til er alt urørt (samme objekt)', () => {
    const st = levende('A')
    expect(streamForSession(st, 'A')).toBe(st)
  })

  it('uden nogen lokal tur er alt urørt', () => {
    const st = levende(null)
    expect(streamForSession(st, 'B')).toBe(st)
  })

  it('handlinger bevares, så B stadig kan sende', () => {
    const st = levende('A')
    expect(streamForSession(st, 'B').send).toBe(st.send)
  })
})
