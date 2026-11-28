import { fireEvent, render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RaekkeTranskript } from './RaekkeTranskript'
import type { ContentBlock } from '../../lib/sseProtocol'

const tool = (id: string, complete = false): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: id }, status: 'done',
  ...({ roundComplete: complete }),
})

describe('round lifecycle before paced synthesis', () => {
  it('settles before synthesis and keeps the same node when another round starts', () => {
    const { container, rerender } = render(<RaekkeTranskript blocks={[tool('a')]} streaming />)
    const first = container.querySelector('.rv-arbejdsrunde')!
    expect(first).toHaveAttribute('data-aktiv-runde')
    rerender(<RaekkeTranskript blocks={[tool('a', true)]} streaming />)
    expect(first).not.toHaveAttribute('data-aktiv-runde')
    rerender(<RaekkeTranskript blocks={[tool('a', true), { type: 'text', text: 'Synthesis', phase: 'commentary' }]} streaming />)
    const synthesis = container.querySelector('.rv-mellem')!
    rerender(<RaekkeTranskript blocks={[tool('a', true), { type: 'text', text: 'Synthesis', phase: 'commentary' }, tool('b')]} streaming />)
    expect(container.querySelector('.rv-arbejdsrunde')).toBe(first)
    expect(container.querySelector('.rv-mellem')).toBe(synthesis)
    expect(first).not.toHaveAttribute('data-aktiv-runde')
  })

  it('keeps an explicit partial answer visible when a later tool arrives', () => {
    const blocks: ContentBlock[] = [tool('a'), { type: 'text', text: 'Answer A', phase: 'final_answer' }, tool('b')]
    const { container } = render(<RaekkeTranskript blocks={blocks} streaming />)
    expect(container.querySelector('.rv-svar')).toHaveTextContent('Answer A')
  })

  it('restores faded outside rounds in their original slots when the head opens', () => {
    const blocks: ContentBlock[] = [tool('a', true), { type: 'text', text: 'Answer A', phase: 'final_answer' },
      tool('b'), { type: 'text', text: 'Answer B', phase: 'final_answer' }]
    const { container, rerender } = render(<RaekkeTranskript blocks={blocks} streaming />)
    const outside = container.querySelector('.rv-historisk-runde')!
    const round = outside.querySelector('.rv-arbejdsrunde')!
    fireEvent.click(round.querySelector('button')!)
    rerender(<RaekkeTranskript blocks={blocks} streaming={false} finalAnswerStarted />)
    expect(outside).toHaveAttribute('data-aaben', 'false')
    fireEvent.click(container.querySelector('.rv-tur')!)
    expect(container.querySelector('.rv-historisk-runde')).toBe(outside)
    expect(outside.querySelector('.rv-arbejdsrunde')).toBe(round)
    expect(round.querySelector('button')).toHaveAttribute('aria-expanded', 'true')
    expect(outside).toHaveAttribute('data-aaben', 'true')
    expect(outside.previousElementSibling).toHaveTextContent('Answer A')
    expect(outside.nextElementSibling).toHaveTextContent('Answer B')
  })
})
