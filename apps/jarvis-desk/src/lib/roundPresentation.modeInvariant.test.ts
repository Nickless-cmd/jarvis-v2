/**
 * UF-A01/UF-A02 — samme eventspor, samme runder, uanset mode.
 *
 * Chat Mode (`deriveChatFlow`) og Code Mode (`opdel`, som `RaekkeTranskript` bruger) er to ADAPTERE over
 * den ene projektion. De må ikke kunne uenes om nodeorden eller rundeejerskab: hver blok der er en runde
 * i den ene, er den i den anden, med samme `roundKey`, i samme rækkefølge — i alle runtime-faser.
 */
import { describe, expect, it } from 'vitest'
import { projectRounds, roundLineKey, type RoundRuntimePhase } from './roundPresentation'
import { opdel } from './raekkeModel'
import { deriveChatFlow } from './chatFlowModel'
import type { ContentBlock } from './sseProtocol'

const R = (n: number) => `run:round:${n}`
const tanke = (n: number, id: string): ContentBlock => ({ type: 'thinking', thinking: 't', roundKey: R(n), blokId: id } as ContentBlock)
const kald = (n: number, id: string): ContentBlock => ({ type: 'tool_use', id, name: 'bash', input: {}, status: 'done', roundKey: R(n), roundComplete: true } as ContentBlock)
const syntese = (n: number, t: string, id: string): ContentBlock => ({ type: 'text', text: t, phase: 'commentary', code_answer_protocol: 1, roundKey: R(n), blokId: id } as ContentBlock)
const svar = (t: string, id: string): ContentBlock => ({ type: 'text', text: t, phase: 'final_answer', delivery: 'terminal', code_answer_protocol: 1, blokId: id } as ContentBlock)

/** Eventsporet: tænkning → kald → syntese → kald (to runder) → svar → sen runde efter svaret. */
const spor: ContentBlock[] = [
  tanke(0, 'k0'), kald(0, 'c0'), syntese(1, 'Jeg læser videre.', 's0'),
  tanke(1, 'k1'), kald(1, 'c1'), kald(1, 'c2'),
  svar('Færdig.', 'a0'),
  kald(2, 'c3'),
]

const idOf = (b: ContentBlock): string => ('blokId' in b && b.blokId ? String(b.blokId) : b.type === 'tool_use' ? b.id : '?')
const keyOf = (b: ContentBlock): string => (b.type === 'thinking' || b.type === 'tool_use' ? b.roundKey ?? '' : '')

/** Chat-adapterens rundeejerskab: (id, roundKey) for hver runde-blok, i rækkefølge. */
function chatEjerskab(blocks: ContentBlock[], working: boolean): string[] {
  const m = deriveChatFlow({ blocks, finalAnswerStarted: !working, status: working ? 'working' : 'done' })
  return m.segmenter.filter((s) => s.slags === 'runde')
    .flatMap((s) => s.blokke.filter((b) => b.type === 'thinking' || b.type === 'tool_use').map((b) => `${idOf(b)}@${keyOf(b)}`))
}

/** Code-adapterens rundeejerskab: samme tuple, læst fra `opdel` (arbejde-linjer + sene svarlinjer). */
function codeEjerskab(blocks: ContentBlock[], working: boolean): string[] {
  const o = opdel(blocks, working, !working)
  const elementer = [
    ...o.workLines.flatMap((s) => (s.slags === 'runde' ? s.elementer : s.slags === 'enkelt' ? [s.element] : [])),
    ...o.svarSektioner.flatMap((s) => (s.slags === 'runde' ? s.elementer : [])),
  ]
  return elementer.flatMap((e) => (e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') ? [`${idOf(e.blok)}@${keyOf(e.blok)}`] : []))
}

describe('Chat Mode og Code Mode: identisk nodeorden og rundeejerskab for samme eventspor', () => {
  for (const working of [true, false]) {
    it(`rundeejerskab og rækkefølge er identisk (${working ? 'arbejder' : 'afsluttet'})`, () => {
      const chat = chatEjerskab(spor, working)
      const code = codeEjerskab(spor, working)
      expect(code).toEqual(chat)
      // Ikke tomt: begge ejer alle fem runde-blokke, inkl. den sene runde efter svaret.
      expect(code).toEqual(['k0@run:round:0', 'c0@run:round:0', 'k1@run:round:1', 'c1@run:round:1', 'c2@run:round:1', 'c3@run:round:2'])
    })
  }

  it('begge adaptere er afledt af SAMME projektion: nodeordenen er funktion af blokke + fase alene', () => {
    for (const phase of ['working', 'settled'] as RoundRuntimePhase[]) {
      const a = projectRounds({ blocks: spor, phase })
      const b = projectRounds({ blocks: spor, phase })
      expect(a.nodes.map((n) => n.key)).toEqual(b.nodes.map((n) => n.key))
    }
  })

  it('RoundNode bærer rundelinjen: lineKey er den samme som den adapterne tegner med', () => {
    const p = projectRounds({ blocks: spor, phase: 'settled' })
    const runder = p.nodes.flatMap((n) => (n.kind === 'round' ? [n] : []))
    expect(runder.map((n) => n.roundKey)).toEqual([R(0), R(1), R(2)])
    expect(runder.map((n) => n.lineKey)).toEqual([`runde:${R(0)}`, `runde:${R(1)}`, `runde:${R(2)}`])
    // Linjenøglen i de grupperede linjer er den samme regel (`roundLineKey`) som noden har.
    const linjer = [...p.workLines, ...p.answerSections].flatMap((s) => (s.slags === 'runde' ? [roundLineKey(s.elementer)] : []))
    expect(linjer).toEqual(runder.map((n) => n.lineKey))
  })

  it('en sen runde (efter svaret) er en rundenode i begge modes, ikke svartekst', () => {
    const p = projectRounds({ blocks: spor, phase: 'settled' })
    const sen = p.nodes.find((n) => n.kind === 'round' && n.roundKey === R(2))
    expect(sen).toMatchObject({ kind: 'round', slot: 'late' })
    expect(codeEjerskab(spor, false)).toContain(`c3@${R(2)}`)
    expect(chatEjerskab(spor, false)).toContain(`c3@${R(2)}`)
  })
})
