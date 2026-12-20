import { renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import { useTurnAnswerBoundary } from './useTurnAnswerBoundary'
import { answerBoundaryIndex } from './codeTurnPresentation'
import type { ContentBlock } from './sseProtocol'
const text = (id: string, extra = {}): ContentBlock => ({ type: 'text', blokId: id, text: id, ...extra })
it('carries the observed answer from logical turn to saved run identity without contaminating the next turn', () => {
  const blocks = [text('work', { phase: 'commentary' }), text('answer', { phase: 'final_answer' })]
  const { unmount } = renderHook(() => useTurnAnswerBoundary('logical-A', blocks, blocks, 'run-A'))
  unmount()
  const changed = [...blocks, text('late', { code_answer_protocol: 1, roundKey: 'late' })]
  const saved = renderHook(() => useTurnAnswerBoundary('run-A', changed, changed))
  expect(answerBoundaryIndex(saved.result.current.blocks)).toBe(1)
  const fresh = renderHook(() => useTurnAnswerBoundary('logical-B', changed, changed, 'run-B'))
  expect(answerBoundaryIndex(fresh.result.current.blocks)).toBe(-1)
})
it('does not pin an answer that the pacing frontier has not reached', () => {
  const blocks = [text('work', { phase: 'commentary' }), text('answer', { phase: 'final_answer' })]
  const view = renderHook(({ source, visible }) => useTurnAnswerBoundary('not-seen', source, visible),
    { initialProps: { source: blocks, visible: blocks.slice(0, 1) } })
  const changed = [...blocks, text('later', { code_answer_protocol: 1 })]
  view.rerender({ source: changed, visible: changed })
  expect(answerBoundaryIndex(view.result.current.blocks)).toBe(-1)
})
