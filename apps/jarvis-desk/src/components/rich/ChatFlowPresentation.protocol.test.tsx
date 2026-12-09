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

it('folds when the terminal block is visible, not when it arrives in the source', () => {
  shown = [blocks[0]!, blocks[1]!, { ...blocks[2], text: '' } as ContentBlock]
  const { container, rerender } = render(<ChatFlowPresentation {...props} />)
  const fold = container.querySelector('.chat-flow-gruppe-ydre')!
  // Den terminale blok er ANKOMMET i kilden, men paceren har endnu ikke malet
  // ét eneste tegn. Folden bliver derfor ÅBEN (Bjørn 9/12-2026): den må ikke
  // lukke før den aktive linje er afleveret. Her stod det modsatte — gaten
  // læste `codeAnswerStarted(blocks)` og lukkede i samme frame som serveren
  // leverede svaret; målt i harnessen 83 ms FØR linjen var afleveret.
  expect(fold).toHaveAttribute('data-aaben', 'true')
  // Paceren maler det første tegn: besvarelsen er nu synlig, og folden lukker.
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
