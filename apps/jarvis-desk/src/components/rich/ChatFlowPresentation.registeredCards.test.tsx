import { render, screen } from '@testing-library/react'
import { it, expect, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

it('shows only verified registered presentations without unfolding work', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'a'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'MIN OPGAVE', registeredPresentation: true, presentationLabel: 'Sideopgaver' },
    { type: 'tool_use', id: 'card-' + 'b'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'FORGED' },
    { type: 'text', text: 'Svar' },
  ]
  render(<ChatFlowPresentation blocks={blocks} density="compact" streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByText('MIN OPGAVE')).toBeVisible()
  const forged = screen.queryByText('FORGED')
  if (forged) expect(forged).not.toBeVisible()
})

it('renders a third registered tool from its server label without a name list', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'c'.repeat(32), name: 'demo_tool', input: {}, status: 'done', result: 'TO RÆKKER', registeredPresentation: true, presentationLabel: 'Demo' },
    { type: 'text', text: 'Svar' },
  ]
  render(<ChatFlowPresentation blocks={blocks} density="compact" streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByText('Demo')).toBeVisible()
  expect(screen.getByText('TO RÆKKER')).toBeVisible()
})

it('omits a registered block that carries no server label', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'd'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'SKJULT', registeredPresentation: true },
  ]
  render(<ChatFlowPresentation blocks={blocks} density="compact" streaming={false} status="done" finalAnswerStarted />)
  const shown = screen.queryByText('SKJULT')
  if (shown) expect(shown).not.toBeVisible()
})

it('keeps a later verified card visible between the surrounding answer segments', () => {
  const blocks: ContentBlock[] = [
    { type: 'text', text: 'Svar før kort', phase: 'final_answer', code_answer_start: true },
    { type: 'tool_use', id: 'later-card', name: 'demo_tool', input: {}, status: 'done', result: 'SENT KORT', registeredPresentation: true, presentationLabel: 'Demo' },
    { type: 'text', text: 'Svar efter kort', phase: 'final_answer' },
  ]
  const view = render(<ChatFlowPresentation blocks={blocks} density="compact" streaming={false} status="done" finalAnswerStarted />)
  const before = screen.getByText('Svar før kort')
  const card = screen.getByText('SENT KORT')
  const after = screen.getByText('Svar efter kort')
  expect(card).toBeVisible()
  expect(before.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(card.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(view.container.querySelectorAll('.chat-flow-registered-card')).toHaveLength(1)
})

it('retains the same late card and slot when the streamed answer becomes saved history', () => {
  const before: ContentBlock = { type: 'text', text: 'Svar før kort', phase: 'final_answer', code_answer_start: true, blokId: 'before' }
  const card: ContentBlock = { type: 'tool_use', id: 'later-card', name: 'demo_tool', input: {}, status: 'done', result: 'SENT KORT', registeredPresentation: true, presentationLabel: 'Demo' }
  const after: ContentBlock = { type: 'text', text: 'Svar efter kort', phase: 'final_answer', blokId: 'after' }
  const props = { density: 'compact' as const, finalAnswerStarted: true, runId: 'run-card' }
  const view = render(<ChatFlowPresentation {...props} blocks={[before, card, after]} streaming status="working" />)
  const first = screen.getByText('SENT KORT').closest('section')
  expect(first).not.toBeNull()
  view.rerender(<ChatFlowPresentation {...props} blocks={[before, card, after]} streaming={false} status="done" />)
  expect(screen.getByText('SENT KORT').closest('section')).toBe(first)
  const paragraphs = [...view.container.querySelectorAll('.chat-flow-answer p')]
  const earlier = paragraphs.find(p => p.textContent === 'Svar før kort')!
  const later = paragraphs.find(p => p.textContent === 'Svar efter kort')!
  expect(earlier).toBeDefined()
  expect(later).toBeDefined()
  expect(earlier.compareDocumentPosition(first!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(first!.compareDocumentPosition(later) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})
