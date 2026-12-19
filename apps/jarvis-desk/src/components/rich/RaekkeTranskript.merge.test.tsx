import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { FoldScenarie } from '../../test-support/FoldScenarie'
import type { ContentBlock } from '../../lib/sseProtocol'

const pacing = vi.hoisted(() => ({ shown: [] as ContentBlock[] }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => pacing.shown }))

const blocks: ContentBlock[] = [
  { type: 'tool_use', id: 'first', name: 'bash', input: {}, status: 'done' },
  { type: 'text', text: 'Original answer', phase: 'final_answer' },
  { type: 'tool_use', id: 'late-a', name: 'bash', input: {}, status: 'done' },
  { type: 'text', text: 'Synthesis A', phase: 'commentary' },
  { type: 'tool_use', id: 'late-b', name: 'bash', input: {}, status: 'done' },
  { type: 'text', text: 'Synthesis B', phase: 'commentary' },
]
describe('late round exit preserves the answer', () => {
  it('waits for pacing, then collapses only work and keeps each text container', () => {
    pacing.shown = blocks.map((block, index) => index === 5 && block.type === 'text' ? { ...block, text: 'Synthesis ' } : block)
    const view = render(<FoldScenarie blocks={blocks} streaming svarRuller />)
    const texts = [...view.container.querySelectorAll('.chat-flow-answer-text')]
    expect(texts.map(x => x.textContent)).toEqual(['Original answer', 'Synthesis A', 'Synthesis'])
    view.rerender(<FoldScenarie blocks={blocks} streaming={false} svarRuller />)
    expect([...view.container.querySelectorAll('.chat-flow-runde[data-plassering="efter"]')].every(x => x.getAttribute('data-levetid') === 'live')).toBe(true)
    pacing.shown = blocks
    view.rerender(<FoldScenarie blocks={blocks} streaming={false} svarRuller={false} />)
    expect([...view.container.querySelectorAll('.chat-flow-runde[data-plassering="efter"]')].every(x => x.getAttribute('data-levetid') === 'kollapset')).toBe(true)
    expect([...view.container.querySelectorAll('.chat-flow-answer-text')]).toEqual(texts)
    expect(texts.map(x => x.textContent)).toEqual(['Original answer', 'Synthesis A', 'Synthesis B'])
    expect(texts[0]!.closest('.chat-flow-runde')).toBeNull()
  })
})

it('does not let an early delivery close the explicit-protocol work phase', () => {
  const source: ContentBlock[] = [
    { type: 'tool_use', id: 'early', name: 'bash', input: {} },
    { type: 'text', text: 'Still working', phase: 'final_answer', code_answer_protocol: 1 },
    { type: 'file', filename: 'report.txt', url: '/report.txt' },
  ]
  pacing.shown = source
  const view = render(<SettingsProvider><FoldScenarie streaming blocks={source} /></SettingsProvider>)
  expect(view.container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
})
