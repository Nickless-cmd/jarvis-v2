import type { ContentBlock } from './sseProtocol'

export const CODE_FOLD_MS = 379

/** Keep later work behind the text the reader has not reached yet. The
 * pacer still advances on its own clock; this only projects its cursor. */
export function codeVisibleBlocks(source: ContentBlock[], paced: ContentBlock[]): ContentBlock[] {
  const end = paced.findIndex((block, index) => block?.type === 'text'
    && source[index]?.type === 'text' && block.text.length < source[index].text.length)
  return end < 0 ? paced : paced.slice(0, end + 1)
}

/** Round-bearing runtime prose can carry legacy heuristic phases, including
 * final_answer on an opening synthesis. Only the explicit boundary/terminal
 * contract may end that work. Phase-only messages retain legacy compatibility. */
export function hasRuntimeAnswerContract(blocks: readonly ContentBlock[]): boolean {
  return blocks.some(b => b?.type === 'text'
    && (b.code_answer_protocol === 1 || b.code_answer_start || b.delivery === 'terminal' || !!b.roundKey))
}

export function answerBoundaryIndex(blocks: readonly ContentBlock[]): number {
  const runtime = hasRuntimeAnswerContract(blocks)
  return blocks.findIndex(b => b?.type === 'text'
    && (b.code_answer_start || b.delivery === 'terminal' || (!runtime && b.phase === 'final_answer')))
}

export function codeAnswerStarted(blocks: readonly ContentBlock[]): boolean {
  const index = answerBoundaryIndex(blocks)
  return index >= 0 && blocks.slice(index).some(b => b?.type === 'text' && b.text.trim().length > 0)
}

export function codeHasLateWork(blocks: readonly ContentBlock[]): boolean {
  const index = answerBoundaryIndex(blocks)
  return index >= 0 && blocks.slice(index + 1).some(b => b?.type === 'tool_use')
}

/** The answer has reached the presentation frontier, but may still contain
 * zero paced glyphs. Start disclosure now; never make the pacer await animation.
 * Future work/answer behind unfinished earlier text cannot trigger it early. */
export function answerPresentationReady(source: readonly ContentBlock[], visible: readonly ContentBlock[]): boolean {
  const boundary = answerBoundaryIndex(source)
  const index = boundary < 0 ? -1 : source.findIndex((b, i) => i >= boundary && b?.type === 'text' && b.text.trim().length > 0)
  return index >= 0 && index < visible.length
}
