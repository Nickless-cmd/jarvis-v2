/**
 * Acceptkrav 37 (stabile komponentreferencer): flyttede blokke og blokke med
 * IDENTISK indhold. Supplerer blokId.test.ts (vækst, replay, hul).
 */
import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer, type StreamState } from './streamReducer'
import { deriveChatFlow } from './chatFlowModel'
import type { StreamEvent } from './sseProtocol'

const msgStart = (id: string): StreamEvent => ({
  type: 'message_start',
  message: { id, model: 't', provider: 'p', lane: 'l', session_id: null, usage: { input_tokens: 1, output_tokens: 0 } },
} as StreamEvent)
const start = (index: number, phase: 'commentary' | 'final_answer' = 'commentary'): StreamEvent =>
  ({ type: 'content_block_start', index, content_block: { type: 'text', text: '', phase } } as StreamEvent)
const delta = (index: number, text: string): StreamEvent =>
  ({ type: 'content_block_delta', index, delta: { type: 'text_delta', text } } as StreamEvent)
const stop = (index: number): StreamEvent => ({ type: 'content_block_stop', index } as StreamEvent)

const kør = (events: StreamEvent[]) => events.reduce<StreamState>(streamReducer, initialStreamState())
const blokIds = (s: StreamState) =>
  Object.values(s.blocks as unknown as Record<string, { blokId?: string; text?: string }>)
    .filter(Boolean).map((b) => b.blokId)
const segIds = (s: StreamState) =>
  deriveChatFlow({ blocks: s.blocks, finalAnswerStarted: s.finalAnswerStarted, status: s.status })
    .segmenter.map((x) => x.id)

describe('blokke med identisk indhold (37)', () => {
  const DUBLET = 'Samme tekst.'

  it('to blokke med byte-ens tekst får forskellige, stabile id’er', () => {
    let s = kør([msgStart('r1'), start(0), delta(0, DUBLET), stop(0), start(1), delta(1, DUBLET), stop(1)])
    const ids = blokIds(s)
    expect(ids).toHaveLength(2)
    expect(new Set(ids).size).toBe(2)
    const seg = segIds(s)
    expect(new Set(seg).size).toBe(seg.length)
    // Teksten i den ene blok ændres ikke af at den anden vokser.
    s = streamReducer(s, delta(1, ' mere'))
    expect(blokIds(s)).toEqual(ids)
    expect(segIds(s)).toEqual(seg)
  })

  it('en tredje identisk blok FORAN (flyttet ind på lavere indeks) rører ikke de to eksisterende', () => {
    const s0 = kør([msgStart('r1'), start(1), delta(1, DUBLET), stop(1), start(2), delta(2, DUBLET), stop(2)])
    const før = (s0.blocks as unknown as Record<string, { blokId?: string }>)
    const id1 = før[1]?.blokId
    const id2 = før[2]?.blokId
    expect(id1).toBeTruthy()
    expect(id1).not.toBe(id2)
    const s1 = [start(0), delta(0, DUBLET), stop(0)].reduce<StreamState>(streamReducer, s0)
    const efter = s1.blocks as unknown as Record<string, { blokId?: string }>
    expect(efter[1]?.blokId).toBe(id1)
    expect(efter[2]?.blokId).toBe(id2)
    expect(efter[0]?.blokId).not.toBe(id1)
    expect(efter[0]?.blokId).not.toBe(id2)
    expect(new Set(blokIds(s1)).size).toBe(3)
  })

  it('en flytning (blokke ankommer i omvendt indeksrækkefølge) bevarer hver blok id', () => {
    const s = kør([
      msgStart('r1'),
      start(2), delta(2, 'C'), stop(2),
      start(0), delta(0, 'A'), stop(0),
      start(1), delta(1, 'B'), stop(1),
    ])
    const b = s.blocks as unknown as Record<string, { blokId?: string; text?: string }>
    const idAf = (t: string) => Object.values(b).find((x) => x?.text === t)?.blokId
    const før = { A: idAf('A'), B: idAf('B'), C: idAf('C') }
    expect(new Set(Object.values(før)).size).toBe(3)
    // Mere tekst i alle tre ændrer ingen id.
    const s2 = [delta(0, '!'), delta(1, '!'), delta(2, '!')].reduce<StreamState>(streamReducer, s)
    const b2 = s2.blocks as unknown as Record<string, { blokId?: string; text?: string }>
    expect(Object.values(b2).find((x) => x?.text === 'A!')?.blokId).toBe(før.A)
    expect(Object.values(b2).find((x) => x?.text === 'B!')?.blokId).toBe(før.B)
    expect(Object.values(b2).find((x) => x?.text === 'C!')?.blokId).toBe(før.C)
  })
})
