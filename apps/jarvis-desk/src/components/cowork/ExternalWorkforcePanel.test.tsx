import { describe, it, expect, vi, beforeEach } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ExternalWorkforcePanel } from './ExternalWorkforcePanel'

const api = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('../../lib/nexusObservabilityApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/nexusObservabilityApi')>()),
  getNexusObservability: api.get,
}))
const cfg = { apiBaseUrl: 'http://x', authToken: 't' }
const snap = {
  generated_at: '2026-12-04T10:00:00Z', read_only: true, sources: { outbox: { status: 'ok' } },
  participants: {
    dot: { principal_id: 'dot', registered: true, display_name: 'Dot', kind: 'agent', role: 'member', mandate_state: 'active', capabilities: [],
      connection_status: { webhook_channel: 'subscribed_active', transport_liveness: 'unknown', transport_liveness_reason: '', last_seen_at: '2020-01-01T00:00:00Z', last_inbound_at: null, last_accepted_delivery_at: null } },
    chatgpt: { principal_id: 'chatgpt', registered: true, display_name: 'ChatGPT', kind: 'agent', role: 'member', mandate_state: 'active', capabilities: [],
      connection_status: { webhook_channel: 'no_active_subscription', transport_liveness: 'unknown', transport_liveness_reason: '', last_seen_at: null, last_inbound_at: null, last_accepted_delivery_at: null } },
  },
  correlations: { source_status: 'ok', tracked_correlations: 1, recent: [{ correlation_id: 'c1',
    stage_reached: { produced: true, queued: true, delivered: true, accepted: true, woken: false, processed: 'unknown', answered: false },
    stage_basis: { produced: 'measured', queued: 'measured', delivered: 'measured', accepted: 'measured', woken: 'unproven', processed: 'unproven', answered: 'measured' }, latency_s: {} }] },
  response_gate: { status: 'ok', items: [{ message_id: 'm1', principal: 'dot', thread_id: 't', correlation_id: 'c1', task_id: 'task-9', work_status: 'open', reply_status: 'none', delivery_status: 'x', decision: '', lineage: { reply_to: null, reply_ids: [], delegations: [] } }] },
}
beforeEach(() => { cleanup(); api.get.mockReset() })

describe('ExternalWorkforcePanel', () => {
  it('viser principaler hver for sig, 7 stadier, tom review-kø og lineage', async () => {
    api.get.mockResolvedValue(snap)
    render(<ExternalWorkforcePanel config={cfg} />)
    expect(await screen.findByText('Dot')).toBeTruthy()
    expect(screen.getByText('ChatGPT')).toBeTruthy()
    expect(document.querySelectorAll('[data-stage]').length).toBe(7)
    expect(document.querySelector('[data-stage="accepted"]')?.getAttribute('data-reached')).toBe('true')
    expect(document.querySelector('[data-stage="woken"]')?.getAttribute('data-reached')).toBe('false')
    expect(document.querySelector('[data-stage="processed"]')?.getAttribute('data-reached')).toBe('unknown')
    expect(screen.getByTestId('review-koe-dot').textContent).toContain('tom')
    expect(screen.getAllByText(/forældet/).length).toBe(1)
    expect(screen.getByText(/revision: unknown/)).toBeTruthy()
    api.get.mockResolvedValue({ ...snap, trace: { correlation_id: 'c1', stages: { produced: { reached: true, basis: 'measured', meaning: 'm' } } } })
    await userEvent.click(screen.getByText('task task-9'))
    await waitFor(() => expect(screen.getByText('Trace c1')).toBeTruthy())
  })
  it('viser fejl ærligt når ruten mangler', async () => {
    api.get.mockImplementation(() => Promise.reject(new Error('404')))
    render(<ExternalWorkforcePanel config={cfg} />)
    expect(await screen.findByText(/kunne ikke læses: 404/)).toBeTruthy()
  })
})
