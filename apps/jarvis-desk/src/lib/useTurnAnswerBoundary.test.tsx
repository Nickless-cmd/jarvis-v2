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
it('never moves an observed boundary backwards when reconnect metadata stamps earlier work', () => {
  const blocks = [text('early', { phase: 'commentary', code_answer_protocol: 1 }), text('locked', { code_answer_start: true })]
  const view = renderHook(({ source }) => useTurnAnswerBoundary('backward-lock', source, source, 'saved-backward-lock'), { initialProps: { source: blocks } })
  const conflict = [text('early', { phase: 'final_answer', code_answer_start: true, delivery: 'terminal' }), ...blocks.slice(1)]
  view.rerender({ source: conflict })
  expect(answerBoundaryIndex(view.result.current.blocks)).toBe(1)
  expect(conflict[0]).toMatchObject({ code_answer_start: true, delivery: 'terminal' })
  view.unmount()
  const saved = renderHook(() => useTurnAnswerBoundary('saved-backward-lock', conflict, conflict))
  expect(answerBoundaryIndex(saved.result.current.blocks)).toBe(1)
})
