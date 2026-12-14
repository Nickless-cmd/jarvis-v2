import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

const tool = (id: string, complete = false): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: id }, status: 'done', roundComplete: complete,
})
const svar = (id: string, text: string): ContentBlock => ({
  type: 'text', phase: 'final_answer', text, delivery: 'terminal', blokId: id,
})

function view(blocks: ContentBlock[], streaming = true) {
  return <ChatFlowPresentation blocks={blocks} streaming={streaming} status={streaming ? 'working' : 'done'}
    mode="living" density="compact" finalAnswerStarted={streaming} />
}

/**
 * Arbejdsrundevisningen er main's segmentmodel, ikke Codex' tidslinje.
 *
 * Codex byggede `answerRoundTimeline` ved siden af `deriveChatFlow` og lagde den
 * ind i svar-lanen. To modeller ejede kronologien, og hale-runden endte som et
 * `rv-historisk-runde`-element inde i besvarelsen. Her maales den model der
 * faktisk ejer fladen: `plassering` i segmentet, `chat-flow-runder-efter` som
 * selvstaendig container, og `blokId` som stabil identitet.
 */
describe('arbejdsrunder paa den fælles flade', () => {
  it('holder runde-identitet, syntesens plads og den stabile blokidentitet', () => {
    const blocks: ContentBlock[] = [tool('a', true), svar('a1', 'Answer A'), tool('b')]
    const { container, rerender } = render(view(blocks))

    const efter = container.querySelector('[data-segment="runde"][data-plassering="efter"]')
    expect(efter).not.toBeNull()
    const runde = efter
    expect(runde).toHaveAttribute('data-plassering', 'efter')
    expect(runde).toHaveAttribute('data-levetid', 'live')

    // Syntesen staar i svar-lanen — den ejer sin egen plads, ikke hale-containeren.
    const tekst = container.querySelector('[data-content-id="a1"]')
    expect(tekst).toHaveTextContent('Answer A')
    expect(efter).not.toContainElement(tekst as HTMLElement)

    rerender(view(blocks, false))
    expect(container.querySelector('[data-segment="runde"][data-plassering="efter"]')).toBe(efter)
    expect(container.querySelector('[data-content-id="a1"]')).toBe(tekst)
  })

  it('beholder hale-runden i sin egen container gennem levetids-skiftet', () => {
    const blocks: ContentBlock[] = [tool('a', true), svar('a1', 'Answer A'), tool('b'), svar('b1', 'Answer B')]
    const { container, rerender } = render(view(blocks))
    const efter = container.querySelector('[data-segment="runde"][data-plassering="efter"]')!
    const runde = efter
    expect(runde).toHaveAttribute('data-levetid', 'live')

    rerender(view(blocks, false))
    expect(container.querySelector('[data-segment="runde"][data-plassering="efter"]')).toBe(efter)
    expect(container.querySelector('[data-segment="runde"]')).toBe(runde)
    // Besvarelsen har sin egen stabile container — den blev ikke revet ned.
    expect(container.querySelector('[data-content-id="a1"]')).toHaveTextContent('Answer A')
  })

  it('holder en delvis besvarelse i live naar en terminal levering ankommer', () => {
    const partial: ContentBlock = { type: 'text', text: 'Partial A.', phase: 'final_answer', code_answer_start: true, blokId: 'partial' }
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
})
