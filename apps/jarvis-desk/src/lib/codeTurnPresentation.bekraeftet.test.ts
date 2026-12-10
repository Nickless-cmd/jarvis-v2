/**
 * Et BEKRÆFTET svar skal have en autoritativ svargrænse (10/12-2026).
 *
 * Runtime bekræfter nu modellens eget slutsvar i stedet for at generere et nyt (ingen ekstra
 * terminal-blok). Blokkene bærer rundeidentitet, så klienten kræver `code_answer_start` eller
 * `delivery: 'terminal'` — `phase: 'final_answer'` alene tæller ikke. Uden grænse blev hele turen
 * arbejde og foldet ind i hovedet, så kun hovedet stod tilbage. Formen her er den PERSISTEREDE.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow } from './chatFlowModel'
import { answerBoundaryIndex } from './codeTurnPresentation'
import type { ContentBlock } from './sseProtocol'

const rk = (n: number) => `run:round:${n}`
const kommentar = (n: number, text: string): ContentBlock =>
  ({ type: 'text', text, phase: 'commentary', roundKey: rk(n) }) as ContentBlock
const kald = (n: number): ContentBlock =>
  ({ type: 'tool_use', id: `k${n}`, name: 'bash', input: {}, roundKey: rk(n) }) as ContentBlock
const svar = (extra: Record<string, unknown>): ContentBlock =>
  ({ type: 'text', text: 'Det samlede svar.', phase: 'final_answer', roundKey: rk(3), ...extra }) as ContentBlock

const tur = (extra: Record<string, unknown>): ContentBlock[] =>
  [kommentar(0, 'Først.'), kald(0), kommentar(1, 'Så.'), kald(1), svar(extra)]
const flow = (blocks: ContentBlock[]) => deriveChatFlow({ blocks, finalAnswerStarted: false, status: 'done' } as never)

describe('et bekræftet svar uden ekstra terminal-blok', () => {
  it('med runtime-stemplet grænse: svaret står uden for hovedet, arbejdet i det', () => {
    const blocks = tur({ delivery: 'terminal', delivery_status: 'completed' })
    expect(answerBoundaryIndex(blocks)).toBe(blocks.length - 1)
    const m = flow(blocks)
    expect(m.finalBlocks.map((b) => (b as { text: string }).text)).toEqual(['Det samlede svar.'])
    expect(m.segmenter.filter((s) => s.slags === 'besvarelse')).toHaveLength(1)
  })

  it('MODPRØVE: uden grænse (den fejlede form) er der ingen svargrænse og intet svar uden for folden', () => {
    const blocks = tur({})
    expect(answerBoundaryIndex(blocks)).toBe(-1)
    // Dette er formen der tømte skærmen: alt tæller som arbejde. Testen pinner at runtime derfor
    // SKAL stemple grænsen — se WorkContentProjection.stamp_closing_boundary.
  })
})
