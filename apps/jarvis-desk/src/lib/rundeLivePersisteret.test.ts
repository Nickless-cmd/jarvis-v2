import { describe, it, expect } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import { foldToolResults } from './foldToolResults'
import { opdel, opdelArbejdsrunder } from './raekkeModel'
import { tildelRunder } from './rundeModel'
import type { StreamEvent, ContentBlock } from './sseProtocol'

const R = (n: number) => `run:round:${n}`
const start = (index: number, content_block: Record<string, unknown>): StreamEvent => ({ type: 'content_block_start', index, content_block } as StreamEvent)
const sys = (kind: string, payload: Record<string, unknown>): StreamEvent => ({ type: 'system_event', kind, payload: { run_id: 'run', ...payload } } as StreamEvent)

/** Det serveren streamer for et forløb med tænkning, tekst, parallelle kald og en rundeløs svar-runde. */
const live = (): ContentBlock[] => {
  const evs: StreamEvent[] = [
    { type: 'message_start', message: { id: 'run', model: 'm', provider: 'p', lane: 'v', session_id: 's', origin: '', usage: { input_tokens: 0, output_tokens: 0 } } } as StreamEvent,
    sys('round_start', { round_key: R(0), round_index: 0 }),
    start(0, { type: 'thinking', thinking: '', round_key: R(0) }),
    start(1, { type: 'text', text: '', phase: 'commentary', code_answer_protocol: 1, round_key: R(0) }),
    { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'Jeg læser.' } } as StreamEvent,
    start(2, { type: 'tool_use', id: 'c0', name: 'bash', input: {}, round_key: R(0) }),
    sys('tool_result', { tool_use_id: 'c0', status: 'completed', result: 'ok' }),
    sys('round_complete', { round_id: 'c0', round_key: R(0), tool_use_ids: ['c0'] }),
    sys('round_start', { round_key: R(1), round_index: 1 }),
    start(3, { type: 'thinking', thinking: '', round_key: R(1) }),
    start(4, { type: 'tool_use', id: 'c1', name: 'bash', input: {}, round_key: R(1) }),
    start(5, { type: 'tool_use', id: 'c2', name: 'bash', input: {}, round_key: R(1) }),
    sys('tool_result', { tool_use_id: 'c1', status: 'completed', result: 'ok' }),
    sys('tool_result', { tool_use_id: 'c2', status: 'completed', result: 'ok' }),
    sys('round_complete', { round_id: 'c1', round_key: R(1), tool_use_ids: ['c1', 'c2'] }),
    sys('round_start', { round_key: R(2), round_index: 2 }),
    start(6, { type: 'thinking', thinking: '', round_key: R(2) }),
    { type: 'content_block_stop', index: 6 } as StreamEvent,
  ]
  return evs.reduce(streamReducer, initialStreamState()).blocks.filter(Boolean) as ContentBlock[]
}

/** Det serveren gemmer (TurnAccumulator.build_blocks): samme runder, kald og resultater parvis. */
const persisteret = (medNoegler: boolean): ContentBlock[] => foldToolResults([
  { type: 'thinking', text: 't', seconds: 1, ...(medNoegler ? { round_key: R(0) } : {}) },
  { type: 'text', text: 'Jeg læser.', phase: 'commentary', ...(medNoegler ? { round_key: R(0) } : {}) },
  { type: 'tool_use', id: 'c0', name: 'bash', input: {}, ...(medNoegler ? { round_key: R(0) } : {}) },
  { type: 'tool_result', tool_use_id: 'c0', status: 'done', content: 'ok' },
  { type: 'thinking', text: 't2', seconds: 1, ...(medNoegler ? { round_key: R(1) } : {}) },
  { type: 'tool_use', id: 'c1', name: 'bash', input: {}, ...(medNoegler ? { round_key: R(1) } : {}) },
  { type: 'tool_result', tool_use_id: 'c1', status: 'done', content: 'ok' },
  { type: 'tool_use', id: 'c2', name: 'bash', input: {}, ...(medNoegler ? { round_key: R(1) } : {}) },
  { type: 'tool_result', tool_use_id: 'c2', status: 'done', content: 'ok' },
  { type: 'thinking', text: 't3', seconds: 1, ...(medNoegler ? { round_key: R(2) } : {}) },
])

const struktur = (bl: ContentBlock[], faerdig = false) => opdelArbejdsrunder(opdel(bl, true, false, true).arbejde, true, faerdig)
  .map((s) => (s.slags === 'runde' ? `runde[${s.elementer.map((e) => (e.slags === 'blok' ? e.blok.type : e.slags)).join(',')}]` : s.slags))

describe('live og persisteret form har samme identitet, kronologi og ejerskab', () => {
  it('samme autoritative runde pr. blok', () => {
    const noegler = (bl: ContentBlock[]) => tildelRunder(bl).map((t) => t?.noegle ?? null)
    expect(noegler(persisteret(true))).toEqual(noegler(live()))
    expect(noegler(live())).toEqual([R(0), R(0), R(0), R(1), R(1), R(1), R(2)])
  })

  it('samme præsentationsstruktur (runder, synteser, rækkefølge)', () => {
    expect(struktur(persisteret(true))).toEqual(struktur(live()))
    // Tænkning uden kald i en senere runde får ingen linje mens turen kører (den forrige linje bærer «Tænker»); den kommer med når visningen er færdig.
    expect(struktur(live())).toEqual(['runde[thinking,tool_use]', 'syntese', 'runde[thinking,tool_use,tool_use]'])
    // Strækning (2/12-2026): runden uden kald og uden tekst imellem hører til samme linje som den forrige.
    expect(struktur(live(), true)).toEqual(['runde[thinking,tool_use]', 'syntese', 'runde[thinking,tool_use,tool_use,thinking]'])
    expect(struktur(persisteret(true), true)).toEqual(struktur(live(), true))
  })

  it('en gemt besked UDEN nøgler er tydeligt udledt, og må ikke udgive sig for autoritativ', () => {
    const t = tildelRunder(persisteret(false))
    expect(t.every((x) => x?.kilde === 'udledt' && x.noegle.startsWith('udledt:'))).toBe(true)
  })

  it('NEGATIV KONTROL: den gamle (tekstbaserede) opdeling ville have givet en anden struktur for samme forløb', () => {
    // Uden nøgler udledes runderne af tekst og rækkefølge, og strukturen er en anden (derfor skal nye beskeder bære nøglen).
    expect(struktur(persisteret(false))).not.toEqual(struktur(persisteret(true)))
  })
})
