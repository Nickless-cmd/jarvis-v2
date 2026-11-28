import { fireEvent, render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

const tool = (id: string, complete = false): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: id }, status: 'done', roundComplete: complete,
})

function view(blocks: ContentBlock[], streaming = true) {
  return <ChatFlowPresentation blocks={blocks} streaming={streaming} status={streaming ? 'working' : 'done'}
    mode="living" density="compact" finalAnswerStarted={false} />
}

describe('chat work rounds shared by Desk and browser', () => {
  it('keeps round identity, synthesis position and manual folds through main-fold toggles', () => {
    const { container, rerender } = render(view([tool('a')]))
    fireEvent.click(container.querySelector('.rv-tur')!)
    fireEvent.click(container.querySelector('.rv-tur')!)
    const first = container.querySelector('.rv-arbejdsrunde[data-round-id="a"]')!
    expect(first).toHaveClass('rv-arbejdsrunde')
    expect(first).toHaveAttribute('data-aktiv-runde')
    fireEvent.click(first.querySelector('button')!)
    const blocks: ContentBlock[] = [tool('a', true), { type: 'text', phase: 'commentary', text: 'Synthesis' }]
    rerender(view(blocks))
    expect(first).not.toHaveAttribute('data-aktiv-runde')
    const synthesis = container.querySelector('.rv-mellem')!
    rerender(view([...blocks, tool('b')]))
    expect(container.querySelector('.rv-arbejdsrunde[data-round-id="a"]')).toBe(first)
    expect(container.querySelector('.rv-mellem')).toBe(synthesis)
    fireEvent.click(container.querySelector('.rv-tur')!)
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-arbejdsrunde[data-round-id="a"]')).toBe(first)
    expect(first.querySelector('button')).toHaveAttribute('aria-expanded', 'true')
    expect(container.querySelector('.toolgroup')).toBeNull()
  })

  it('restores faded rounds between partial answers in their original transcript slots', () => {
    const blocks: ContentBlock[] = [tool('a', true),
      { type: 'text', phase: 'final_answer', text: 'Answer A' }, tool('b'),
      { type: 'text', phase: 'final_answer', text: 'Answer B' }]
    const { container, rerender } = render(view(blocks))
    const outside = container.querySelector('.rv-historisk-runde')!
    const round = outside.querySelector('.rv-arbejdsrunde')!
    fireEvent.click(round.querySelector('button')!)
    expect(outside.previousElementSibling).toHaveTextContent('Answer A')
    expect(outside.nextElementSibling).toHaveTextContent('Answer B')
    rerender(view(blocks, false))
    expect(outside).toHaveAttribute('data-aaben', 'false')
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-historisk-runde')).toBe(outside)
    expect(outside).toHaveAttribute('data-aaben', 'true')
    expect(outside.querySelector('.rv-arbejdsrunde')).toBe(round)
    expect(round.querySelector('button')).toHaveAttribute('aria-expanded', 'true')
  })

})

it('keeps a partial answer container when a distinct terminal delivery starts and stops', () => {
  const partial: ContentBlock = { type: 'text', text: 'Partial A.', phase: 'final_answer', blokId: 'partial' }
  const terminal: ContentBlock = { type: 'text', text: 'Final answer.', phase: 'final_answer',
    delivery: 'terminal', blokId: 'terminal' }
  const { container, rerender } = render(view([partial]))
  const original = container.querySelector('[data-content-id="partial"]')
  expect(original).not.toBeNull()
  rerender(view([partial, terminal]))
  expect(container.querySelector('[data-content-id="partial"]')).toBe(original)
  expect(original).toHaveTextContent('Partial A.')
  expect(original).not.toHaveTextContent('Final answer.')
  expect(container.querySelector('[data-content-id="terminal"]')).toHaveTextContent('Final answer.')
  rerender(view([partial, terminal], false))
  expect(container.querySelector('[data-content-id="partial"]')).toBe(original)
})
