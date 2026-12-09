import type { ContentBlock } from './sseProtocol'

export const CODE_FOLD_MS = 379

/** Keep later work behind the text the reader has not reached yet. The
 * pacer still advances on its own clock; this only projects its cursor. */
export function codeVisibleBlocks(source: ContentBlock[], paced: ContentBlock[]): ContentBlock[] {
  const end = paced.findIndex((block, index) => block?.type === 'text'
    && source[index]?.type === 'text' && block.text.length < source[index].text.length)
  return end < 0 ? paced : paced.slice(0, end + 1)
}

export function codeAnswerStarted(blocks: readonly ContentBlock[]): boolean {
  const explicitProtocol = blocks.some((b) => b?.type === 'text' && b.code_answer_protocol === 1)
  return blocks.some((block) => block?.type === 'text' && block.text.trim().length > 0
    && (block.code_answer_start || block.delivery === 'terminal' || (!explicitProtocol && block.phase === 'final_answer')))
}

export function codeHasLateWork(blocks: readonly ContentBlock[]): boolean {
  const explicitProtocol = blocks.some((b) => b?.type === 'text' && b.code_answer_protocol === 1)
  let answer = false
  for (const block of blocks) {
    if (block?.type === 'text' && (block.code_answer_start || block.delivery === 'terminal' || (!explicitProtocol && block.phase === 'final_answer'))) answer = true
    else if (answer && block?.type === 'tool_use') return true
  }
  return false
}

/** The answer has reached the presentation frontier, but may still contain
 * zero paced glyphs. Start disclosure now; never make the pacer await animation.
 * Future work/answer behind unfinished earlier text cannot trigger it early. */
export function answerPresentationReady(source: readonly ContentBlock[], visible: readonly ContentBlock[]): boolean {
  const explicit = source.some((b) => b?.type === 'text' && b.code_answer_protocol === 1)
  const index = source.findIndex((b) => b?.type === 'text' && b.text.trim().length > 0
    && (b.code_answer_start || b.delivery === 'terminal' || (!explicit && b.phase === 'final_answer')))
  return index >= 0 && index < visible.length
}
