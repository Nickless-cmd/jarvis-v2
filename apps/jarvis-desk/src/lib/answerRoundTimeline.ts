import type { ContentBlock } from './sseProtocol'

export type AnswerTimelineItem =
  | { kind: 'content'; key: string; block: ContentBlock }
  | { kind: 'round'; key: string; blocks: ContentBlock[] }

/** Runtime batch identity splits consecutive rounds even without prose. */
export function startsNewRound(previous: readonly ContentBlock[], next: ContentBlock): boolean {
  if (next.type !== 'tool_use') return false
  const last = [...previous].reverse().find((block) => block.type === 'tool_use')
  if (last?.type !== 'tool_use') return false
  if (last.roundId && next.roundId) return last.roundId !== next.roundId
  return last.roundComplete === true && !next.roundComplete
}

/** Preserve the original slots after an explicit answer segment. Work after
 * an answer belongs to the same transcript, even when its presentation fades. */
export function answerRoundTimeline(blocks: readonly ContentBlock[]): AnswerTimelineItem[] {
  const items: AnswerTimelineItem[] = []
  const identity = (block: ContentBlock, fallback: string) =>
    (block.type === 'text' || block.type === 'thinking') && block.blokId ? block.blokId : fallback
  let work: ContentBlock[] = []
  const flush = () => {
    if (!work.length) return
    const tool = work.find((b) => b.type === 'tool_use')
    if (tool?.type === 'tool_use') items.push({ kind: 'round', key: `round:${tool.id}`, blocks: work })
    else work.forEach((block, index) => items.push({ kind: 'content', key: identity(block, `work:${items.length}:${index}`), block }))
    work = []
  }
  blocks.forEach((block, index) => {
    if (startsNewRound(work, block)) flush()
    if (block.type === 'text' || block.type === 'image' || block.type === 'file' || block.type === 'video') {
      flush()
      items.push({ kind: 'content', key: identity(block, `content:${index}`), block })
    } else work.push(block)
  })
  flush()
  return items
}
