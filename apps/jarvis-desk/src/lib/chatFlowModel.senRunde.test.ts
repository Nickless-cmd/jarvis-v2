/**
 * ÉN LOGISK BESVARELSE med sene runder (10/12-2026, Bjørns live-forløb).
 *
 * Forløbet: tidlige synteser/runder → fold → svar → syntese/runde 1 → syntese/runde 2 → turstop.
 * Kontrakten, som den måles her gennem den FAKTISKE `streamReducer`, event for event:
 *
 *  1. hver kildeblok har præcis ÉN destination (partition, ingen tab, ingen dublet);
 *  2. et segments `nøgle` ændrer sig aldrig når der appendes — heller ikke ved turstop;
 *  3. sene runder ligger i `plassering: 'efter'`, og teksten mellem dem er besvarelse;
 *  4. den første svargrænse flytter sig ikke fremad af nye værktøjer eller terminal levering;
 *  5. live, replay og genforbindelse giver samme segmentering.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow } from './chatFlowModel'
import { initialStreamState, liveChatBlokke, streamReducer, type StreamState } from './streamReducer'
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
  blok(index, { type: 'text', text: '', phase: 'commentary', round_key: runde(n) }), delta(index, text), stop(index),
]
const kald = (index: number, n: number, id: string): StreamEvent[] => [
  blok(index, { type: 'tool_use', id, name: 'bash', input: {}, round_key: runde(n) }), stop(index),
]

const events: StreamEvent[] = [
  start,
  ...kommentar(0, 0, 'syntese 0'), ...kald(1, 0, 'k0'),
  ...kommentar(2, 1, 'syntese 1'), ...kald(3, 1, 'k1'),
  // Første autoritative svargrænse — runtime-ejet, ikke en tekstlængde.
  blok(4, { type: 'text', text: '', phase: 'final_answer', code_answer_start: true, code_answer_protocol: 1, round_key: runde(2) }),
  delta(4, 'Svaret begynder.'), stop(4),
  // Efter første foldning: syntese/runde 1 og syntese/runde 2.
  ...kommentar(5, 3, 'sen syntese 1'), ...kald(6, 3, 'k3'),
  ...kommentar(7, 4, 'sen syntese 2'), ...kald(8, 4, 'k4'),
  { type: 'message_stop' } as StreamEvent,
]

const flow = (s: StreamState, afsluttet = false) => deriveChatFlow({
  blocks: liveChatBlokke(s), finalAnswerStarted: true, status: afsluttet ? 'done' : 'working',
} as never)

const prefix = (n: number) => events.slice(0, n).reduce(streamReducer, initialStreamState())

describe('sene runder efter første svargrænse', () => {
  it('hver kildeblok har præcis én destination ved hvert prefiks', () => {
    for (let n = 1; n <= events.length; n += 1) {
      const s = prefix(n)
      const m = flow(s, n === events.length)
      const kilde = liveChatBlokke(s).filter(Boolean)
      const ude = m.segmenter.flatMap((x) => x.blokke)
      expect(ude).toHaveLength(kilde.length)
      expect(new Set(ude).size).toBe(ude.length)
      expect(ude).toEqual(kilde)
    }
  })

  it('et eksisterende segments nøgle ændrer sig aldrig ved append eller turstop', () => {
    let forrige: string[] = []
    for (let n = 1; n <= events.length; n += 1) {
      const nu = flow(prefix(n), n === events.length).segmenter.map((x) => x.nøgle)
      expect(nu.slice(0, forrige.length)).toEqual(forrige)
      forrige = nu
    }
    expect(new Set(forrige).size).toBe(forrige.length)
  })

  it('sene runder ligger efter svaret, og teksten imellem er besvarelse', () => {
    const m = flow(prefix(events.length), true)
    const roller = m.segmenter.map((x) => `${x.slags}/${x.plassering}`)
    expect(roller[0]).toBe('runde/foer')
    const foersteSvar = m.segmenter.findIndex((x) => x.slags === 'besvarelse')
    expect(m.segmenter[foersteSvar]!.plassering).toBe('foerste')
    // Alt efter den første grænse er 'efter' — runder som runder, tekst som besvarelse.
    for (const s of m.segmenter.slice(foersteSvar + 1)) expect(s.plassering).toBe('efter')
    expect(m.segmenter.filter((x) => x.slags === 'runde' && x.plassering === 'efter')).not.toHaveLength(0)
    const efterTekst = m.segmenter.slice(foersteSvar).flatMap((x) => x.blokke)
      .filter((b) => b.type === 'text').map((b) => (b as { text: string }).text)
    expect(efterTekst).toEqual(['Svaret begynder.', 'sen syntese 1', 'sen syntese 2'])
  })

  it('den første svargrænse flytter sig ikke når nye værktøjer og turstop kommer', () => {
    const grænse = (n: number) => liveChatBlokke(prefix(n)).findIndex((b) => b?.type === 'text' && b.code_answer_start)
    const naaet = events.findIndex((e) => e.type === 'content_block_start'
      && (e as { content_block: { code_answer_start?: boolean } }).content_block.code_answer_start) + 1
    const foerst = grænse(naaet) // lige efter svaret er begyndt
    expect(foerst).toBeGreaterThanOrEqual(0)
    for (let n = naaet + 1; n <= events.length; n += 1) expect(grænse(n)).toBe(foerst)
  })

  it('replay og genforbindelse giver samme segmentering som den levende tur', () => {
    const levende = flow(prefix(events.length), true).segmenter.map((x) => [x.nøgle, x.slags, x.plassering])
    const genforbundet = flow(events.slice(1).reduce(streamReducer, prefix(events.length)), true).segmenter
      .map((x) => [x.nøgle, x.slags, x.plassering])
    expect(genforbundet).toEqual(levende)
  })
})
