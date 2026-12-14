/**
 * SEGMENTIDENTITETEN (`nøgle`) = `gruppeId` + første bloks anker.
 *
 * Den afløser et løbenummer pr. gruppe, som forskubbede sig når et helt
 * segment blev indsat tidligere i samme runde. Efter første svar er
 * efterfølgende syntesetekst også svar; kun egentligt arbejde danner runder.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow } from './chatFlowModel'
import { initialStreamState, streamReducer, liveChatBlokke, type StreamState } from './streamReducer'
import type { ContentBlock, StreamEvent } from './sseProtocol'

const R = 'run:round:0'

const tekst = (text: string, over: Record<string, unknown> = {}): ContentBlock =>
  ({ type: 'text', text, phase: 'commentary', roundKey: R, ...over }) as ContentBlock
const svarTekst = (blokId: string): ContentBlock =>
  ({ type: 'text', text: 'svar', phase: 'final_answer', code_answer_start: true, blokId }) as ContentBlock
const kald = (id: string, roundKey = R): ContentBlock =>
  ({ type: 'tool_use', id, name: 'bash', input: {}, roundKey }) as ContentBlock

const segmenter = (blocks: ContentBlock[]) =>
  deriveChatFlow({ blocks, finalAnswerStarted: false, status: 'working' }).segmenter
const noegler = (blocks: ContentBlock[]) => segmenter(blocks).map((s) => s.nøgle)
const unikke = (n: string[]) => new Set(n).size === n.length

describe('et helt segment indsat tidligere i samme roundKey', () => {
  it('rører ikke de eksisterende segmenters identitet', () => {
    const eksisterende = [kald('k1'), svarTekst('b2'), kald('k2')]
    const foer = noegler(eksisterende)
    const efter = noegler([tekst('tidlig', { blokId: 'b7' }), svarTekst('b8'), ...eksisterende])
    expect(efter).toHaveLength(foer.length + 2)
    expect(efter.slice(2)).toEqual(foer)
    expect(unikke(efter)).toBe(true)
  })

  it('heller ikke når det indsatte er et kald og de eksisterende er persisterede', () => {
    const eksisterende = [kald('k1'), svarTekst('b2'), kald('k2')]
    const foer = noegler(eksisterende)
    const efter = noegler([kald('k0'), svarTekst('b8'), ...eksisterende])
    expect(efter.slice(2)).toEqual(foer)
  })
})

describe('blandede keyed og unkeyed blokke', () => {
  it('levende blokke bruger blokId, persisterede den dokumenterede fallback', () => {
    expect(noegler([tekst('persisteret'), svarTekst('b2'), tekst('levende', { blokId: 'b3' })]))
      .toEqual([`${R}|text:0`, 'b2']) // Later synthesis remains answer content.
  })

  it('en indsat LEVENDE blok forskubber ikke de persisteredes forekomst', () => {
    const foer = noegler([tekst('persisteret')])
    const efter = noegler([tekst('levende', { blokId: 'b3', roundKey: 'other-round' }), tekst('persisteret')])
    expect(efter[1]).toBe(foer[0])
  })

  it('forekomsten tælles pr. roundKey, så en anden runde foran ikke rykker nøglen', () => {
    const sidst = tekst('persisteret', { roundKey: 'run:round:1' })
    const foer = segmenter([sidst])[0]!
    const efter = segmenter([tekst('tidligere runde'), sidst])[1]!
    expect(efter.id).not.toBe(foer.id) // kilde-id'et tælles på tværs og flytter sig
    expect(efter.nøgle).toBe(foer.nøgle)
  })

  it('blokke helt uden roundKey bærer ankeret alene', () => {
    const blokke = [tekst('a', { roundKey: undefined }), svarTekst('b2'), tekst('b', { roundKey: undefined, blokId: 'b3' })]
    expect(noegler(blokke)).toEqual(['text:0', 'b2'])
    expect(segmenter(blokke)[1]!.blokke).toEqual(blokke.slice(1))
  })

  it('en ledende skill-flade lægger ikke sin identitet på segmentet', () => {
    const flade = { type: 'skill_surface', matches: [], primary: false } as ContentBlock
    const k = { type: 'tool_use', id: 'k1', name: 'bash', input: {} } as ContentBlock
    expect(noegler([flade, k])).toEqual(noegler([k]))
  })
})

describe('flere segmenter med samme roundKey', () => {
  it('får unikke identiteter', () => {
    const s = segmenter([
      tekst('a', { blokId: 'b0' }), svarTekst('b1'),
      kald('k2'), svarTekst('b2'),
      kald('k3'), svarTekst('b3'),
      kald('k1'),
    ])
    expect(s.filter((x) => x.gruppeId === R)).toHaveLength(4)
    expect(unikke(s.map((x) => x.nøgle))).toBe(true)
  })

  it('append i et segment ændrer ikke dets identitet', () => {
    const foer = noegler([kald('k1')])
    expect(noegler([kald('k1'), tekst('efter', { blokId: 'b4' }), kald('k2')])).toEqual(foer)
  })
})

describe('replay gennem den faktiske streamReducer', () => {
  const start: StreamEvent = {
    type: 'message_start',
    message: {
      id: 'r1', model: 'test', provider: 'p', lane: 'l', session_id: null,
      usage: { input_tokens: 1, output_tokens: 0 },
    },
  } as StreamEvent
  const blok = (index: number, cb: Record<string, unknown>): StreamEvent =>
    ({ type: 'content_block_start', index, content_block: cb }) as StreamEvent
  const delta = (index: number, text: string): StreamEvent =>
    ({ type: 'content_block_delta', index, delta: { type: 'text_delta', text } }) as StreamEvent
  const events: StreamEvent[] = [
    start,
    blok(0, { type: 'text', text: '', phase: 'commentary', round_key: 'r1:round:0' }),
    delta(0, 'syntese'),
    blok(1, { type: 'tool_use', id: 'k1', name: 'bash', input: {}, round_key: 'r1:round:0' }),
    blok(2, { type: 'text', text: '', phase: 'final_answer', code_answer_start: true }),
    delta(2, 'svar'),
    blok(3, { type: 'text', text: '', phase: 'commentary', round_key: 'r1:round:0' }),
    delta(3, 'mere'),
  ]
  const af = (s: StreamState) => noegler(liveChatBlokke(s))

  it('replay giver samme identiteter som den levende liste, event for event', () => {
    let levende = initialStreamState()
    let forrige: string[] = []
    events.forEach((event, i) => {
      levende = streamReducer(levende, event)
      const nu = af(levende)
      // Listen vokser kun: det der allerede står, beholder sin identitet.
      expect(nu.slice(0, forrige.length)).toEqual(forrige)
      expect(af(events.slice(0, i + 1).reduce(streamReducer, initialStreamState()))).toEqual(nu)
      forrige = nu
    })
    expect(forrige).toHaveLength(2)
    expect(segmenter(liveChatBlokke(levende))[1]!.blokke.filter(b => b.type === 'text').map(b => b.text)).toEqual(['svar', 'mere'])
    expect(unikke(forrige)).toBe(true)
    // Genforbindelse: samme blokke sendt igen oven på den levende tilstand.
    expect(af(events.slice(1).reduce(streamReducer, levende))).toEqual(forrige)
  })
})
