import { useRef } from 'react'
import type { ContentBlock } from './sseProtocol'
import { answerBoundaryIndex } from './codeTurnPresentation'

type Anchor = { id?: string; index: number }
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
      local.current.anchor = { id: source.blokId, index }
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
  if (index < 0 || (declared >= 0 && declared <= index)) return { blocks, visible }
  const stamp = (items: ContentBlock[]) => items.map((b, i) =>
    i === index && b?.type === 'text' && !b.code_answer_start ? { ...b, code_answer_start: true } : b)
  return { blocks: stamp(blocks), visible: stamp(visible) }
}
