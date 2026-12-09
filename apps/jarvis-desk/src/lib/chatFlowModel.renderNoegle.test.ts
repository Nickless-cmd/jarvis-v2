/**
 * RENDER-NØGLEN — gruppe + type, ikke segmentets første blok.
 *
 * Bjørn 9/12-2026: «gruppeId er nu baseret på roundKey, men rendereren bruger
 * fortsat key={segment.id}. Verificér, at den nye gruppeidentitet faktisk får
 * den strukturelle betydning, vi kræver. Skeln mellem rundeidentitet,
 * segmentidentitet og blokidentitet. Du må ikke bare erstatte alle React-keys
 * med roundKey, da én runde kan have flere præsentationssegmenter.»
 *
 * De tre identiteter, holdt fra hinanden:
 *
 *   blokidentitet   `blokId` — stemplet ved fødslen, rører sig aldrig
 *   segmentidentitet `id`    — segmentets FØRSTE bloks kildeidentitet
 *   rundeidentitet  `gruppeId` — serverens `roundKey`
 *   render-nøgle    `nøgle`  — gruppe + første bloktype + løbenummer
 *
 * `id` skifter når en tidligere blok i samme runde ankommer sent. `gruppeId`
 * gør ikke — men er ikke unik, fordi en runde kan have flere segmenter.
 * `nøgle` er begge dele, og det er den React ser.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow, type ChatFlowInput } from './chatFlowModel'
import { initialStreamState, streamReducer, liveChatBlokke, type StreamState } from './streamReducer'
import type { ContentBlock, StreamEvent } from './sseProtocol'

const tekst = (
  text: string,
  phase?: 'commentary' | 'final_answer',
  roundKey?: string,
): ContentBlock =>
  ({ type: 'text', text, ...(phase ? { phase } : {}), ...(roundKey ? { roundKey } : {}) }) as ContentBlock

const kald = (id: string, roundKey?: string): ContentBlock =>
  ({ type: 'tool_use', id, name: 'bash', input: {}, ...(roundKey ? { roundKey } : {}) }) as ContentBlock

const svar = (blocks: ContentBlock[], over: Partial<ChatFlowInput> = {}) =>
  deriveChatFlow({
    blocks,
    workingStep: null,
    rundeEtiketter: {},
    tankeResumeer: {},
    finalAnswerStarted: false,
    status: 'working',
    arbejdeEfterSvar: false,
    ...over,
  } as ChatFlowInput)

const noegler = (blocks: ContentBlock[]) => svar(blocks).segmenter.map((s) => s.nøgle)

describe('render-nøglen er stabil hvor segment-id’et ikke er', () => {
  it('INDSÆTTELSE af en tidligere manglende første blok: nøglen står stille, id’et skifter', () => {
    // SSE adresserer blokke med indeks. En genforbindelse kan levere en
    // TIDLIGERE blok i samme runde efter den senere er vist. Segmentets
    // første blok skifter → `id` skifter → containeren ville remounte.
    // `gruppeId` og `nøgle` er begge uændrede, så React beholder instansen.
    const sent = [kald('k2', 'run:round:0')]
    const tidligt = [kald('k1', 'run:round:0'), kald('k2', 'run:round:0')]
    const a = svar(sent)
    const b = svar(tidligt)
    expect(a.segmenter).toHaveLength(1)
    expect(b.segmenter).toHaveLength(1)
    expect(b.segmenter[0]!.id).not.toBe(a.segmenter[0]!.id) // id'et flytter sig
    expect(b.segmenter[0]!.nøgle).toBe(a.segmenter[0]!.nøgle) // nøglen gør ikke
    expect(b.segmenter[0]!.gruppeId).toBe(a.segmenter[0]!.gruppeId)
  })

  it('en syntese der ankommer FORAN rundens arbejde remounter ikke arbejdet', () => {
    // Runden har to præsentationssegmenter: syntese (text) og arbejde
    // (tool_use). Diskriminatoren er første bloktype, så arbejdets nøgle er
    // den samme før og efter syntesen lander.
    const kunArbejde = svar([kald('k1', 'run:round:0')])
    const begge = svar([tekst('mellem', 'commentary', 'run:round:0'), kald('k1', 'run:round:0')])
    expect(noegler([kald('k1', 'run:round:0')])).toEqual(kunArbejde.segmenter.map((s) => s.nøgle))
    const arbejdeFoer = kunArbejde.segmenter.find((s) => s.slags === 'runde')!
    const arbejdeEfter = begge.segmenter.find((s) => s.blokke.some((b) => b.type === 'tool_use'))!
    expect(arbejdeEfter.nøgle).toBe(arbejdeFoer.nøgle)
  })

  it('FLERE segmenter med samme roundKey får unikke nøgler', () => {
    // En runde kan have flere præsentationssegmenter: syntese → slutsvar →
    // MERE syntese i samme runde. De to `runde`-segmenter deler `gruppeId`,
    // så gruppen alene er ikke en brugbar React-key — løbenummeret pr.
    // første bloktype er det der gør dem unikke.
    const model = svar([
      tekst('før', 'commentary', 'run:round:0'),
      tekst('slutsvar', 'final_answer'),
      tekst('efter', 'commentary', 'run:round:0'),
    ])
    const runder = model.segmenter.filter((s) => s.slags === 'runde')
    expect(runder).toHaveLength(2)
    expect(runder[0]!.gruppeId).toBe(runder[1]!.gruppeId)
    expect(runder[0]!.nøgle).not.toBe(runder[1]!.nøgle)
    const alle = model.segmenter.map((s) => s.nøgle)
    expect(new Set(alle).size).toBe(alle.length)
  })

  it('BLANDEDE keyed/unkeyed blokke: en blok uden nøgle smelter ind i gruppen', () => {
    // En ældre server kan levere roundKey på nogle blokke og ikke andre.
    // En blok UDEN nøgle har ingen grænse at hævde — den hører til den gruppe
    // den står i. Det er den eneste adfærd der ikke taber eller duplikerer
    // den, og den giver præcis én destination for hver blok.
    const blandet = svar([kald('k1', 'run:round:0'), kald('k2'), kald('k3', 'run:round:0')])
    expect(blandet.segmenter).toHaveLength(1)
    expect(blandet.segmenter[0]!.gruppeId).toBe('run:round:0')
    expect(blandet.segmenter[0]!.blokke).toHaveLength(3)

    // En LEDENDE blok uden nøgle har ingen gruppe at smelte ind i: den falder
    // tilbage til sit eget segment-id, som før feltet fandtes.
    const alene = svar([kald('k2')])
    expect(alene.segmenter[0]!.gruppeId).toBe(alene.segmenter[0]!.id)
  })

  it('nøglen er unik i en hel, blandet tur', () => {
    const model = svar([
      kald('k1', 'run:round:0'),
      tekst('syntese 1', 'commentary', 'run:round:0'),
      kald('k2', 'run:round:1'),
      tekst('slutsvar', 'final_answer'),
      kald('k3', 'run:round:2'),
    ])
    const alle = model.segmenter.map((s) => s.nøgle)
    expect(new Set(alle).size).toBe(alle.length)
    // Præcis én destination: hver blok står i netop ét segment.
    const blokke = model.segmenter.reduce((n, s) => n + s.blokke.length, 0)
    expect(blokke).toBe(5)
  })
})

describe('replay gennem den FAKTISKE reducer', () => {
  const msgStart = (runId: string): StreamEvent => ({
    type: 'message_start',
    message: {
      id: runId, model: 'test', provider: 'p', lane: 'l', session_id: null,
      usage: { input_tokens: 1, output_tokens: 0 },
    },
  } as StreamEvent)

  const blokStart = (index: number, cb: Record<string, unknown>): StreamEvent => ({
    type: 'content_block_start', index, content_block: cb,
  } as StreamEvent)

  const delta = (index: number, text: string): StreamEvent => ({
    type: 'content_block_delta', index, delta: { type: 'text_delta', text },
  } as StreamEvent)

  const runde = (runId: string, n: number): StreamEvent => ({
    type: 'system_event', kind: 'round_start',
    payload: { run_id: runId, round_key: `${runId}:round:${n}`, round_index: n },
  } as StreamEvent)

  const reduce = (events: StreamEvent[]): StreamState =>
    events.reduce(streamReducer, initialStreamState())

  const noeglerAf = (s: StreamState) =>
    deriveChatFlow({
      blocks: liveChatBlokke(s),
      finalAnswerStarted: s.finalAnswerStarted,
      status: s.status,
    }).segmenter.map((segment) => segment.nøgle)

  it('samme event-strøm to gange giver samme nøgler', () => {
    const run = 'r1'
    const events: StreamEvent[] = [
      msgStart(run),
      runde(run, 0),
      blokStart(0, { type: 'text', text: '', phase: 'commentary' }),
      delta(0, 'første syntese'),
      blokStart(1, { type: 'tool_use', id: 'k1', name: 'bash', input: {} }),
      runde(run, 1),
      blokStart(2, { type: 'tool_use', id: 'k2', name: 'bash', input: {} }),
    ]
    const a = reduce(events)
    const b = reduce(events)
    expect(noeglerAf(b)).toEqual(noeglerAf(a))
  })

  it('en reconnect der gentager strømmen giver samme nøgler', () => {
    // Replay = de samme events én gang til oven på den eksisterende tilstand.
    // Nøglen må ikke skifte af den grund — det ville remounte containeren.
    const run = 'r1'
    const events: StreamEvent[] = [
      msgStart(run),
      runde(run, 0),
      blokStart(0, { type: 'tool_use', id: 'k1', name: 'bash', input: {} }),
    ]
    const foer = reduce(events)
    const efter = reduce([...events, ...events.slice(1)])
    expect(noeglerAf(efter)).toEqual(noeglerAf(foer))
  })
})
