import { expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { BlocksRenderer } from './BlocksRenderer'
import { MessageRow } from './MessageRow'

vi.mock('./RoutinePauseApproval', () => ({ RoutinePauseApproval: ({ name }: { name: string }) => <p>Godkendelse: {name}</p> }))

it('renders a classified pause approval in the transcript', () => {
  render(<BlocksRenderer blocks={[{ type: 'routine_pause_approval', approvalId: 'rpa-' + 'a'.repeat(32), revision: 1, name: 'Daglig plan' }]} density="compact" streaming={false} />)
  expect(screen.getByText('Godkendelse: Daglig plan')).toBeInTheDocument()
})

it.each(['chat', 'code'] as const)('shows the approval in the actual %s message row', (presentation) => {
  render(<MessageRow presentation={presentation} chatMode="calm" status="done" role="assistant"
    blocks={[{ type: 'routine_pause_approval', approvalId: 'rpa-' + 'a'.repeat(32), revision: 1, name: 'Daglig plan' }]}
    density="compact" streaming={false} config={{ apiBaseUrl: 'https://example.test', authToken: 'test-token' }} />)
  expect(screen.getByText('Godkendelse: Daglig plan')).toBeInTheDocument()
})
