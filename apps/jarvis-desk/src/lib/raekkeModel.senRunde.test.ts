/**
 * Code Mode: ÉN LOGISK BESVARELSE med sene runder (10/12-2026) — samme forløb som chat-modellens
 * `chatFlowModel.senRunde.test.ts`, gennem den FAKTISKE `streamReducer`, event for event.
 *
 * To klassifikationsveje (chat: `segmenter`, code: `opdel`) skal give den samme partition:
 * hver kildeblok præcis ét sted, ingen tab, ingen dublet, og tidlige synteser/runder i hovedet,
 * sene runder og tekst efter første svargrænse UDEN FOR det.
 */
import { describe, expect, it } from 'vitest'
import { opdel } from './raekkeModel'
import { initialStreamState, liveChatBlokke, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const start = {
  type: 'message_start',
  message: { id: 'r1', model: 'm', provider: 'p', lane: 'l', session_id: null, usage: { input_tokens: 1, output_tokens: 0 } },
} as StreamEvent
const blok = (index: number, cb: Record<string, unknown>): StreamEvent =>
  ({ type: 'content_block_start', index, content_block: cb }) as StreamEvent
const delta = (index: number, text: string): StreamEvent =>
  ({ type: 'content_block_delta', index, delta: { type: 'text_delta', text } }) as StreamEvent
const stop = (index: number): StreamEvent => ({ type: 'content_block_stop', index }) as StreamEvent
const runde = (n: number) => `r1:round:${n}`
const kommentar = (index: number, n: number, text: string): StreamEvent[] => [
  blok(index, { type: 'text', text: '', phase: 'commentary', round_key: runde(n), code_answer_protocol: 1 }), delta(index, text), stop(index),
]
const kald = (index: number, n: number, id: string): StreamEvent[] => [
  blok(index, { type: 'tool_use', id, name: 'bash', input: { command: 'ls' }, status: 'done', result: 'ok', round_key: runde(n) }), stop(index),
]

const events: StreamEvent[] = [
  start,
  ...kommentar(0, 0, 'syntese 0'), ...kald(1, 0, 'k0'),
  ...kommentar(2, 1, 'syntese 1'), ...kald(3, 1, 'k1'),
  blok(4, { type: 'text', text: '', phase: 'final_answer', code_answer_start: true, code_answer_protocol: 1, round_key: runde(2) }),
  delta(4, 'Svaret begynder.'), stop(4),
  ...kommentar(5, 3, 'sen syntese 1'), ...kald(6, 3, 'k3'),
  ...kommentar(7, 4, 'sen syntese 2'), ...kald(8, 4, 'k4'),
  { type: 'message_stop' } as StreamEvent,
]

const delt = (n: number, faerdig: boolean) => {
  const blokke = liveChatBlokke(events.slice(0, n).reduce(streamReducer, initialStreamState())).filter(Boolean)
  const o = opdel(blokke, !faerdig, true, true, faerdig)
  const arbejdeIds = o.arbejde.flatMap((e) => e.slags === 'blok' ? [e.blok] : [])
  const svarKald = o.svarSektioner.flatMap((s) => s.slags === 'runde'
    ? s.elementer.flatMap((e) => e.slags === 'blok' ? [e.blok] : []) : [])
  const svarTekst = o.svarSektioner.flatMap((s) => s.slags === 'blokke' ? s.blokke : [])
  return { blokke, o, arbejdeIds, svarKald, svarTekst }
}

describe('code-mode partition af sene runder', () => {
  it('hvert værktøjskald har præcis én destination ved hvert prefiks', () => {
    for (let n = 1; n <= events.length; n += 1) {
      const { blokke, arbejdeIds, svarKald } = delt(n, n === events.length)
      const kilde = blokke.filter((b) => b.type === 'tool_use')
      const ude = [...arbejdeIds, ...svarKald].filter((b) => b.type === 'tool_use')
      expect(ude).toHaveLength(kilde.length)
      expect(new Set(ude).size).toBe(ude.length)
    }
  })

  it('ved turstop: tidlige kald i hovedet, sene kald og al tekst fra første grænse uden for det', () => {
    const { arbejdeIds, svarKald, svarTekst, o } = delt(events.length, true)
    expect(arbejdeIds.map((b) => (b as { id: string }).id)).toEqual(['k0', 'k1'])
    expect(svarKald.map((b) => (b as { id: string }).id)).toEqual(['k3', 'k4'])
    expect(svarTekst.map((b) => (b as { text: string }).text)).toEqual(['Svaret begynder.', 'sen syntese 1', 'sen syntese 2'])
    expect(o.svar.map((b) => (b as { text?: string }).text)).toEqual(expect.arrayContaining(['Svaret begynder.']))
  })

  it('en sen runde flytter ikke svarets nøgle (ellers remountes paragraffen)', () => {
    const foer = delt(events.findIndex((e) => e.type === 'content_block_stop' && (e as { index: number }).index === 4) + 1, false)
    const efter = delt(events.length, true)
    expect(efter.o.svarSektioner.filter((s) => s.slags === 'blokke').map((s) => (s as { noegle: string }).noegle).slice(0, 1))
      .toEqual(foer.o.svarSektioner.filter((s) => s.slags === 'blokke').map((s) => (s as { noegle: string }).noegle).slice(0, 1))
  })
})
