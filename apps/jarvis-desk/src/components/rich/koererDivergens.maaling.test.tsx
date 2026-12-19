import { fireEvent, render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

it.each(['chat', 'code'] as const)('turens signal fortsætter ved manuel foldning i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'tool', name: 'read_file', input: {}, status: 'done' }
  const answer: ContentBlock = { type: 'text', text: 'Svar', phase: 'final_answer', code_answer_start: true }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `running-${presentation}` }
  const { container, rerender } = render(<MessageRow {...props} blocks={[tool]} />)
  expect(container.querySelector('.rv-tur')).not.toBeVisible()
  expect(container.querySelector('[data-round-state="active"]')).toBeVisible()
  rerender(<MessageRow {...props} blocks={[tool, answer]} />)
  const head = container.querySelector('.rv-tur')!
  expect(head).toBeVisible()
  expect(head).toHaveAttribute('data-koerer')
  fireEvent.click(head)
  expect(head).toHaveAttribute('aria-expanded', 'true')
  expect(head).toHaveAttribute('data-koerer')
})
