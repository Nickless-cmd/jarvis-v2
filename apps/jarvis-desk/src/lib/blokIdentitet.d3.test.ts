/**
 * Acceptkrav 37 (stabile komponentreferencer): FLYTTEDE blokke og blokke med
 * IDENTISK INDHOLD. Identiteten er stemplet ved fødslen (server-`blok_id`, ellers
 * løbenummer) — aldrig udledt af indhold eller position.
 */
import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer, type StreamState } from './streamReducer'
import { deriveChatFlow } from './chatFlowModel'
import type { StreamEvent } from './sseProtocol'

const msgStart = (runId: string): StreamEvent => ({
  type: 'message_start',
  message: { id: runId, model: 't', provider: 'p', lane: 'l', session_id: null, usage: { input_tokens: 1, output_tokens: 0 } },
} as StreamEvent)
const start = (index: number, blok_id?: string, phase?: 'commentary' | 'final_answer'): StreamEvent => ({
  type: 'content_block_start', index,
  content_block: { type: 'text', text: '', ...(blok_id ? { blok_id } : {}), ...(phase ? { phase } : {}) },
} as StreamEvent)
const delta = (index: number, text: string): StreamEvent => ({
  type: 'content_block_delta', index, delta: { type: 'text_delta', text },
} as StreamEvent)
const korrektion = (block_id: string, previous: string, corrected: string, start_: number, end: number): StreamEvent => ({
  type: 'system_event', kind: 'scan_correction',
  payload: { run_id: 'r1', surface_id: 's1', revision: 1, block_id, start: start_, end, previous, corrected, reason: 'x' },
} as unknown as StreamEvent)

const kør = (events: StreamEvent[], s: StreamState = initialStreamState()) => events.reduce(streamReducer, s)
const tekster = (s: StreamState) => s.blocks.map((b) => (b && b.type === 'text' ? b.text : null))
const ids = (s: StreamState) => s.blocks.map((b) => (b && 'blokId' in b ? b.blokId : null))
const segmentIds = (s: StreamState) =>
  deriveChatFlow({ blocks: s.blocks, finalAnswerStarted: s.finalAnswerStarted, status: s.status }).segmenter.map((x) => x.id)

const SAMME = 'Tallet er 42.'

describe('blokke med identisk indhold (37)', () => {
  it('to blokke med præcis samme tekst har forskellige, uforanderlige id’er', () => {
    let s = kør([msgStart('r1'), start(0, undefined, 'commentary'), start(1, undefined, 'commentary')])
    s = kør([delta(0, SAMME), delta(1, SAMME)], s)
    expect(tekster(s)).toEqual([SAMME, SAMME])
    const [a, b] = ids(s)
    expect(a && b && a !== b).toBe(true)
    // Teksten vokser videre i den ene — den andens id rører sig ikke.
    const foer = ids(s)
    s = kør([delta(1, ' Og mere.')], s)
    expect(ids(s)).toEqual(foer)
    expect(tekster(s)).toEqual([SAMME, SAMME + ' Og mere.'])
  })

  it('segment-nøglerne (React-keys) er forskellige for identiske blokke og står stille', () => {
    let s = kør([msgStart('r1'), start(0, 'A', 'commentary')])
    s = kør([delta(0, SAMME)], s)
    const medEn = segmentIds(s)
    s = kør([{ type: 'content_block_stop', index: 0 } as StreamEvent, start(1, 'B', 'final_answer'), delta(1, SAMME)], s)
    const medTo = segmentIds(s)
    expect(new Set(medTo).size).toBe(medTo.length)
    expect(medTo[0]).toBe(medEn[0]) // den første blok blev ikke genfødt af at en tvilling dukkede op
  })

  it('en korrektion adresseret med block_id rammer KUN den adresserede af to identiske blokke', () => {
    let s = kør([msgStart('r1'), start(0, 'A', 'commentary'), start(1, 'B', 'final_answer')])
    s = kør([delta(0, SAMME), delta(1, SAMME)], s)
    const rettet = kør([korrektion('B', '42', '43', 10, 12)], s)
    expect(tekster(rettet)).toEqual([SAMME, 'Tallet er 43.'])
    // Replay af samme korrektion er et no-op (ingen dobbelt-rettelse).
    const igen = kør([korrektion('B', '42', '43', 10, 12)], rettet)
    expect(tekster(igen)).toEqual(['Tallet er 42.', 'Tallet er 43.'])
    expect(ids(igen)).toEqual(ids(s))
  })
})

describe('flyttede blokke (37)', () => {
  it('en blok der ankommer FORAN en eksisterende (lavere indeks) forskubber positionen, ikke id’et', () => {
    let s = kør([msgStart('r1'), start(2, 'B', 'final_answer'), delta(2, SAMME)])
    const idB = ids(s)[2]
    const nøgleB = segmentIds(s)
    // Et kald foran (i en tur UDEN arbejde er al tekst svar, så en tekstblok ville ikke adskille rollerne).
    s = kør([{ type: 'content_block_start', index: 0, content_block: { type: 'tool_use', id: 'k0', name: 'bash', input: {} } } as StreamEvent], s)
    expect(ids(s)[2]).toBe(idB)
    expect(segmentIds(s).at(-1)).toBe(nøgleB[0])
  })

  it('en korrektion følger block_id til blokkens NYE position — ikke det gamle indeks', () => {
    // B blev født på indeks 2; derefter fødes A på indeks 0. Korrektionen til B
    // rammer B (nu med en anden nabo/position), og aldrig A med samme tekst.
    const s = kør([msgStart('r1'), start(2, 'B', 'final_answer'), delta(2, SAMME), start(0, 'A', 'commentary'), delta(0, SAMME)])
    const rettet = kør([korrektion('B', '42', '43', 10, 12)], s)
    expect(tekster(rettet)[0]).toBe(SAMME)
    expect(tekster(rettet)[2]).toBe('Tallet er 43.')
    // Og omvendt: A kan rettes uden at røre B.
    const rettetA = kør([korrektion('A', '42', '41', 10, 12)], s)
    expect(tekster(rettetA)[0]).toBe('Tallet er 41.')
    expect(tekster(rettetA)[2]).toBe(SAMME)
  })

  it('en korrektion til et ukendt/forsvundet block_id ændrer intet', () => {
    const s = kør([msgStart('r1'), start(0, 'A', 'commentary'), delta(0, SAMME)])
    const efter = kør([korrektion('FORSVUNDET', '42', '43', 10, 12)], s)
    expect(tekster(efter)).toEqual([SAMME])
    expect(ids(efter)).toEqual(ids(s))
  })

  it('en korrektion hvis `previous` ikke længere matcher (blok flyttet/ændret) afvises', () => {
    const s = kør([msgStart('r1'), start(0, 'A', 'commentary'), delta(0, SAMME)])
    const efter = kør([korrektion('A', 'XX', '43', 10, 12)], s)
    expect(tekster(efter)).toEqual([SAMME])
  })
})
