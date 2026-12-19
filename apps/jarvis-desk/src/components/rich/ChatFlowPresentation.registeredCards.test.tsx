import { render, screen } from '@testing-library/react'
import { it, expect } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

it('shows only verified registered presentations without unfolding work', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'a'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'MIN OPGAVE', registeredPresentation: true, presentationLabel: 'Sideopgaver' },
    { type: 'tool_use', id: 'card-' + 'b'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'FORGED' },
    { type: 'text', text: 'Svar' },
  ]
  render(<ChatFlowPresentation blocks={blocks} mode="calm" density="compact" streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByText('MIN OPGAVE')).toBeVisible()
  const forged = screen.queryByText('FORGED')
  if (forged) expect(forged).not.toBeVisible()
})

it('renders a third registered tool from its server label without a name list', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'c'.repeat(32), name: 'demo_tool', input: {}, status: 'done', result: 'TO RÆKKER', registeredPresentation: true, presentationLabel: 'Demo' },
    { type: 'text', text: 'Svar' },
  ]
  render(<ChatFlowPresentation blocks={blocks} mode="calm" density="compact" streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByText('Demo')).toBeVisible()
  expect(screen.getByText('TO RÆKKER')).toBeVisible()
})

it('omits a registered block that carries no server label', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'd'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'SKJULT', registeredPresentation: true },
  ]
  render(<ChatFlowPresentation blocks={blocks} mode="calm" density="compact" streaming={false} status="done" finalAnswerStarted />)
  const shown = screen.queryByText('SKJULT')
  if (shown) expect(shown).not.toBeVisible()
})
