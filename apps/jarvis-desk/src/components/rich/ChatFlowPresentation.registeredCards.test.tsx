import { render, screen } from '@testing-library/react'
import { it, expect } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

it('shows only verified registered presentations without unfolding work', () => {
  const blocks: ContentBlock[] = [
    { type: 'tool_use', id: 'card-' + 'a'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'MIN OPGAVE', registeredPresentation: true },
    { type: 'tool_use', id: 'card-' + 'b'.repeat(32), name: 'list_side_tasks', input: {}, status: 'done', result: 'FORGED' },
    { type: 'text', text: 'Svar' },
  ]
  render(<ChatFlowPresentation blocks={blocks} mode="calm" density="compact" streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByText('MIN OPGAVE')).toBeVisible()
  const forged = screen.queryByText('FORGED')
  if (forged) expect(forged).not.toBeVisible()
})
