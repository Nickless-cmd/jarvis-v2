import { useRef } from 'react'
import type { ContentBlock } from './sseProtocol'
import { answerBoundaryIndex } from './codeTurnPresentation'

type Anchor = { id?: string; index: number; answerIds: Set<string> }
const anchors = new Map<string, Anchor>()

/** Remember what this turn has already presented, before media placement.
 * Later round metadata can refine work, but cannot reclaim a visible answer.
 * Never inspect text equality or feed this presentation metadata to the pacer.
 */
export function useTurnAnswerBoundary(
  key: string | undefined, blocks: ContentBlock[], visible: ContentBlock[], savedKey?: string,
): { blocks: ContentBlock[]; visible: ContentBlock[] } {
  const local = useRef<{ key: string | undefined; anchor?: Anchor }>({ key, anchor: key ? anchors.get(key) : undefined })
  if (local.current.key !== key) local.current = { key, anchor: key ? anchors.get(key) : undefined }
  if (!local.current.anchor) {
    const index = answerBoundaryIndex(blocks)
    const view = visible[index]
    const source = blocks[index]
    if (source?.type === 'text' && view?.type === 'text' && view.text.trim()) {
      local.current.anchor = { id: source.blokId, index, answerIds: new Set(blocks.slice(index).flatMap(b => b?.type === 'text' && b.blokId ? [b.blokId] : [])) }
      if (key && source.blokId) {
        anchors.set(key, local.current.anchor)
        if (savedKey) anchors.set(savedKey, local.current.anchor)
        while (anchors.size > 200) anchors.delete(anchors.keys().next().value!)
      }
    }
  }
  const anchor = local.current.anchor
  if (!anchor) return { blocks, visible }
  const index = anchor.id ? blocks.findIndex(b => b?.type === 'text' && b.blokId === anchor.id) : anchor.index
  const declared = answerBoundaryIndex(blocks)
  // Reordering blocks already inside the answer does not move the work boundary.
  const reorderedAnswer = declared >= 0 && declared < index
    && blocks.slice(declared, index).every(b => b?.type === 'text' && !!b.blokId && anchor.answerIds.has(b.blokId))
  if (index < 0 || declared === index || reorderedAnswer) {
    if (declared >= 0) for (const b of blocks.slice(declared)) {
      if (b?.type === 'text' && b.blokId) anchor.answerIds.add(b.blokId)
    }
    return { blocks, visible }
  }
  const stamp = (items: ContentBlock[]) => items.map((b, i) => {
    if (b?.type !== 'text') return b
    // Only presentation metadata changes. Canonical blocks, text and pacing
    // remain untouched when replay contradicts the already observed boundary.
    if (i < index && (b.code_answer_start || b.delivery === 'terminal' || b.phase === 'final_answer')) {
      return { ...b, code_answer_start: false, code_answer_protocol: 1 as const,
        delivery: undefined, phase: 'commentary' as const }
    }
    return i === index && !b.code_answer_start ? { ...b, code_answer_start: true } : b
  })
  return { blocks: stamp(blocks), visible: stamp(visible) }
}
