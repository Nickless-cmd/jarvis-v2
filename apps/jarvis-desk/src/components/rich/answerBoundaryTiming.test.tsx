import { fireEvent, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import { RaekkeTranskript } from './RaekkeTranskript'
import { foldToolResults } from '../../lib/foldToolResults'
import { codeVisibleBlocks } from '../../lib/codeTurnPresentation'
import { initialStreamState, streamReducer, type StreamState } from '../../lib/streamReducer'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => shown }))
afterEach(() => { shown = [] })
const work: ContentBlock = { type: 'text', text: 'Checking files.', phase: 'commentary', code_answer_protocol: 1 }
const tool: ContentBlock = { type: 'tool_use', id: 'tool', name: 'read_file', input: {}, status: 'done' }
const answer: ContentBlock = { type: 'text', text: 'The result.', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true }
describe.each(['Chat', 'Code'])('%s answer boundary timing', mode => {
  const foldSelector = mode === 'Chat' ? '.chat-flow-gruppe-ydre' : '.rv-gruppe-ydre'
  const answerSelector = mode === 'Chat' ? '.chat-flow-answer' : '.rv-svar'
  const view = (source: ContentBlock[], signal: boolean) => mode === 'Chat'
    ? <ChatFlowPresentation mode="living" density="compact" blocks={source} streaming status="working" finalAnswerStarted={signal} />
    : <RaekkeTranskript blocks={codeVisibleBlocks(source, shown)} runtimeBlokke={source} streaming finalAnswerStarted={signal} />
  it.each([false, true])('folds at the first visible answer glyph, never at the frontier or a terminal signal (%s)', signal => {
    const source = [work, tool, answer]
    shown = [{ ...work, text: 'C' }, tool, { ...answer, text: '' }]
    const { container, rerender } = render(view(source, signal))
    const fold = container.querySelector(foldSelector)!
    expect(fold).toHaveAttribute('data-aaben', 'true')
    shown = [work, tool, { ...answer, text: '' }]
    rerender(view(source, signal))
    // UF-V03/UF-A07: grænsen/framen alene lukker ikke hovedet — først første SYNLIGE tegn.
    expect(fold).toHaveAttribute('data-aaben', 'true')
    shown = [work, tool, { ...answer, text: 'T' }]
    rerender(view(source, signal))
    expect(fold).toHaveAttribute('data-aaben', 'false')
    expect(container.querySelector(answerSelector)?.textContent ?? '').not.toContain('The result.')
    shown = source
    rerender(view(source, signal))
    const node = container.querySelector(answerSelector)!
    expect(node).toHaveTextContent('The result.')
    rerender(view(source, true))
    expect(container.querySelector(answerSelector)).toBe(node)
    expect(fold).toHaveAttribute('data-aaben', 'false')
  })
  it('keeps the production legacy opening and syntheses inside the fold', () => {
    const opening: ContentBlock = { type: 'text', text: 'Opening synthesis.', phase: 'final_answer', roundKey: 'run:round:0' }
    const middle: ContentBlock = { type: 'text', text: 'Middle synthesis.', phase: 'commentary', roundKey: 'run:round:1' }
    const terminal: ContentBlock = { type: 'text', text: 'Delivered result.', phase: 'final_answer', delivery: 'terminal', roundKey: 'run:round:2' }
    const source = [opening, tool, middle]
    shown = source
    const { container, rerender } = render(view(source, false))
    const fold = container.querySelector(foldSelector)!
    expect(fold).toHaveAttribute('data-aaben', 'true')
    expect(fold).toHaveTextContent('Middle synthesis.')
    expect(container.querySelector(answerSelector)?.textContent ?? '').toBe('')
    shown = [...source, terminal]
    rerender(view(shown, true))
    expect(fold).toHaveAttribute('data-aaben', 'false')
    expect(fold).toHaveTextContent('Middle synthesis.')
    const reply = container.querySelector(answerSelector)!
    expect(reply).toHaveTextContent('Delivered result.')
    expect(reply).not.toHaveTextContent('synthesis')
    shown = foldToolResults([...source, terminal].map(b => ({ ...b, round_key: 'roundKey' in b ? b.roundKey : undefined })))
    rerender(view(shown, true))
    expect(container.querySelector(answerSelector)).toHaveTextContent('Delivered result.')
    expect(container.querySelector(answerSelector)).not.toHaveTextContent('synthesis')
    fireEvent.click(container.querySelector('button[aria-expanded]')!)
    expect(container.querySelector(foldSelector)).toHaveTextContent('Opening synthesis.')
    expect(container.querySelector(foldSelector)).toHaveTextContent('Middle synthesis.')
  })
  it('does not reparent visible answer text on late/replayed fallback boundaries', () => {
    let state: StreamState = { ...initialStreamState(), activeRunId: 'run', blocks: [work, tool, answer] }
    shown = state.blocks
    const { container, rerender } = render(view(state.blocks, false))
    const node = container.querySelector(answerSelector)!
    for (const index of [0, 2, 0]) {
      const before = state
      state = streamReducer(state, { type: 'system_event', kind: 'code_answer_boundary', payload: { run_id: 'run', index } })
      expect(state).toBe(before)
      shown = state.blocks
      rerender(view(state.blocks, true))
      expect(container.querySelector(answerSelector)).toBe(node)
      expect(node).toHaveTextContent('The result.')
      expect(node).not.toHaveTextContent('Checking files.')
    }
  })
})
