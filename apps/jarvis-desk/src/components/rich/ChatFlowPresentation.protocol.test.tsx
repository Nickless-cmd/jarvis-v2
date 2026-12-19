import { fireEvent, render } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

let shown: ContentBlock[] | undefined
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => shown ?? blocks }))
afterEach(() => { shown = undefined; vi.useRealTimers() })
const tool = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'read_file', input: { path: `${id}.txt` }, status: 'done' })
const text = (value: string, start = false): ContentBlock => ({ type: 'text', text: value, code_answer_protocol: 1, code_answer_start: start, phase: start ? 'final_answer' : 'commentary' })
const blocks = [tool('before'), text('Arbejdsnotat.'), text('Det oprindelige svar.', true), tool('lateA'), text('Syntese A.'), tool('lateB'), text('Syntese B.')]
const props = { mode: 'living' as const, density: 'compact' as const, streaming: true, status: 'working' as const, finalAnswerStarted: true, blocks }

it.each(['hung', 'reconnecting'] as const)('holder et uafklaret run åbent under %s', status => {
  const pending = [tool(`pending-${status}`), text('Arbejde uden leveret svar.')]
  const { container } = render(<ChatFlowPresentation {...props} blocks={pending}
    streaming={false} status={status} finalAnswerStarted={false} />)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
})

it.each(['done', 'interrupted', 'error'] as const)('retains the opening when a turn stops before tools or an answer: %s', status => {
  const opening = [text('Opening already seen.')]
  const { container, rerender } = render(<ChatFlowPresentation {...props} blocks={opening} finalAnswerStarted={false} />)
  rerender(<ChatFlowPresentation {...props} blocks={opening} finalAnswerStarted={false} streaming={false} status={status} />)
  const head = container.querySelector('.rv-tur')!
  expect(head).not.toBeVisible()
  expect(container.querySelector('.chat-flow-work-details')).toHaveTextContent('Opening already seen.')
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
})

it('starts folding at the first visible answer glyph, not at the frontier (UF-V03/UF-A08)', () => {
  shown = [blocks[0]!, { ...blocks[1], text: 'A' } as ContentBlock, { ...blocks[2], text: '' } as ContentBlock]
  const { container, rerender } = render(<ChatFlowPresentation {...props} />)
  const fold = container.querySelector('.chat-flow-gruppe-ydre')!
  expect(fold).toHaveAttribute('data-aaben', 'true')
  shown = [blocks[0]!, blocks[1]!, { ...blocks[2], text: '' } as ContentBlock]
  rerender(<ChatFlowPresentation {...props} />)
  expect(fold).toHaveAttribute('data-aaben', 'true')
  expect(container.querySelector('.chat-flow-answer')).not.toHaveTextContent('Det oprindelige svar.')
  shown = [blocks[0]!, blocks[1]!, { ...blocks[2], text: 'D' } as ContentBlock]
  rerender(<ChatFlowPresentation {...props} />)
  expect(fold).toHaveAttribute('data-aaben', 'false')
  // Svaret paces SYNLIGT mens folden er nede — ingen skjult overflade at dumpe bag.
  expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('D')
  rerender(<ChatFlowPresentation {...props} streaming={false} status="done" paceFinalAnswer />)
  expect(fold).toHaveAttribute('data-aaben', 'false')
})

it('keeps answer and both syntheses stable in order while only rounds collapse', () => {
  vi.useFakeTimers()
  const onPaced = vi.fn()
  const { container, rerender } = render(<ChatFlowPresentation {...props} paceFinalAnswer onAnswerPaced={onPaced} />)
  const answerNodes = [...container.querySelectorAll('.chat-flow-answer-text')]
  const ordered = container.querySelector('.chat-flow-answer')!
  expect([...ordered.children].map((e) => e.className)).toEqual([
    'chat-flow-answer-text', 'chat-flow-runde', 'chat-flow-answer-text', 'chat-flow-runde', 'chat-flow-answer-text',
  ])
  expect(container.querySelectorAll('[data-levetid="live"]')).toHaveLength(2)
  expect(onPaced).not.toHaveBeenCalled()
  rerender(<ChatFlowPresentation {...props} streaming={false} status="done" paceFinalAnswer onAnswerPaced={onPaced} />)
  const afterNodes = [...container.querySelectorAll('.chat-flow-answer-text')]
  answerNodes.forEach((node, index) => expect(afterNodes[index]).toBe(node))
  expect(ordered).toHaveTextContent('Det oprindelige svar.')
  expect(ordered).toHaveTextContent('Syntese A.')
  expect(ordered).toHaveTextContent('Syntese B.')
  expect(container.querySelectorAll('[data-levetid="kollapset"]')).toHaveLength(2)
  // Overdragelsen er AFKOBLET foldens varighed (Bjørn 9/12-2026): den fyrer i
  // det øjeblik pacerens cursor har indhentet kilden, uanset om fold-animationen
  // er 379 ms, 200 ms eller 0. Trin 0 målte 0 px scrollhop ved et instant
  // skift, så der er intet layout-hop at skjule bag en forsinkelse.
  expect(onPaced).toHaveBeenCalledOnce()
  fireEvent.click(container.querySelector('.rv-tur')!)
  const details = container.querySelector('.chat-flow-work-details')!
  // Foldet bærer kun arbejdet FØR svaret; de to sene runder står åbne på deres egen
  // plads mellem synteserne (side-bfbddc76a8) — ikke kopieret ned i folden.
  expect(details.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(1)
  expect(ordered.querySelectorAll('[data-levetid="aaben"]')).toHaveLength(2)
  expect(details).not.toHaveTextContent('Det oprindelige svar.')
})


it('retains revealed round details while the head closes', () => {
  const { container } = render(<ChatFlowPresentation {...props} />)
  fireEvent.click(container.querySelector('.rv-tur')!)
  const details = container.querySelector('.chat-flow-work-details')!
  expect(details.querySelector('.rv-arbejdsrunde')).not.toBeNull()
  fireEvent.click(container.querySelector('.rv-tur')!)
  expect(container.querySelector('.chat-flow-work-details')).toBe(details)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('inert')
})

it('keeps the late round active after mechanical completion until its successor has a visible glyph', () => {
  const late = { ...tool('late'), roundComplete: true } as ContentBlock
  const source = [tool('before'), text('Answer.', true), late, text('New finding.')]
  shown = [source[0]!, source[1]!, source[2]!, { ...source[3], text: '' } as ContentBlock]
  const { container, rerender } = render(<ChatFlowPresentation {...props} blocks={source} />)
  const round = container.querySelector('.chat-flow-runde [data-code-round]')!
  expect(round).toHaveAttribute('data-mechanical-complete', 'true')
  expect(round).toHaveAttribute('data-round-state', 'active')
  shown = [source[0]!, source[1]!, source[2]!, { ...source[3], text: 'N' } as ContentBlock]
  rerender(<ChatFlowPresentation {...props} blocks={source} />)
  expect(container.querySelector('.chat-flow-runde [data-code-round]')).toBe(round)
  expect(round).not.toHaveAttribute('data-round-state', 'active')
  // A caught-up buffer and a pause do not resurrect that round.
  rerender(<ChatFlowPresentation {...props} blocks={shown} />)
  expect(round).not.toHaveAttribute('data-round-state', 'active')
})

it('viser kun én aktiv arbejdsrunde i den åbne fold', () => {
  const active = [{ ...tool('single-active'), status: 'running' } as ContentBlock]
  const { container } = render(<ChatFlowPresentation {...props} blocks={active} finalAnswerStarted={false} />)
  const fold = container.querySelector('.chat-flow-gruppe-ydre')!
  expect(fold).toHaveAttribute('data-aaben', 'true')
  expect(fold.querySelector('[data-round-state="active"]')).toBeVisible()
  expect(fold.querySelectorAll('.chat-flow-round, [data-round-state="active"]')).toHaveLength(1)
})

it('viser først turhovedet når svaret folder arbejdsforløbet', () => {
  const active = [{ ...tool('head-active'), status: 'running' } as ContentBlock]
  const { container, rerender } = render(<ChatFlowPresentation {...props} blocks={active} finalAnswerStarted={false} />)
  expect(container.querySelector('.rv-tur')).not.toBeVisible()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  rerender(<ChatFlowPresentation {...props} blocks={[...active, text('Svar.', true)]} />)
  expect(container.querySelector('.rv-tur')).toBeVisible()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
})

it('genåbner ikke automatisk hvis streamingfronten kortvarigt mangler efter et synligt svar', () => {
  const source = [tool('latch'), text('Visible answer.', true)]
  shown = source
  const { container, rerender } = render(<ChatFlowPresentation {...props} blocks={source} runId="latch-run" turId="latch-turn" />)
  const fold = container.querySelector('.chat-flow-gruppe-ydre')!
  expect(fold).toHaveAttribute('data-aaben', 'false')
  shown = [source[0]!, { ...source[1]!, text: '' } as ContentBlock]
  rerender(<ChatFlowPresentation {...props} blocks={source} runId="latch-run" turId="latch-turn" />)
  expect(fold).toHaveAttribute('data-aaben', 'false')
})
