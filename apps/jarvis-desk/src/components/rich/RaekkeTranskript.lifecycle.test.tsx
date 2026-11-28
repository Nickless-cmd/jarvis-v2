import { render } from '@testing-library/react'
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

  // Codex' tidslinje gjorde den sene runde til et `rv-historisk-runde`-element
  // inde i besvarelsen. Main's model ejer den som `rv-sen-runde` paa sin EGEN
  // plads i svar-lanen — samme adfaerd, den model der faktisk renderer.
  it('beholder den sene runde paa sin plads naar hovedet foldes ud', () => {
    const blocks: ContentBlock[] = [tool('a', true), { type: 'text', text: 'Answer A', phase: 'final_answer' },
      tool('b'), { type: 'text', text: 'Answer B', phase: 'final_answer' }]
    const { container, rerender } = render(<RaekkeTranskript blocks={blocks} streaming />)
    const sen = container.querySelector('.rv-sen-runde')
    expect(sen).not.toBeNull()
    // Runden staar MELLEM de to synteser — dens oprindelige plads.
    expect(sen!.previousElementSibling).toHaveTextContent('Answer A')
    expect(sen!.nextElementSibling).toHaveTextContent('Answer B')

    rerender(<RaekkeTranskript blocks={blocks} streaming={false} finalAnswerStarted />)
    // Samme node efter turen er slut — pladsen og identiteten er bevaret.
    expect(container.querySelector('.rv-sen-runde')).toBe(sen)
  })
})
