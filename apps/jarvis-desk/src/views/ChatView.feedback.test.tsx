/**
 * ChatView integrationstest for `message_feedback`-indgangen.
 *
 * Sikrer at selve ChatView-fladen kobler op/ned-stemmer på persisterede
 * assistent-svar, kalder POST `/chat/messages/{id}/feedback` med
 * `{ vote, session_id }` (uden `user_id`), og læser stemmen tilbage fra
 * GET `/chat/sessions/{session_id}/feedback` efter reload.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ChatView } from './ChatView'
import { SessionProvider } from '../contexts/SessionContext'
import { StreamProvider } from '../contexts/StreamContext'
import { SettingsProvider } from '../contexts/SettingsContext'
import { PanelProvider } from '../contexts/PanelContext'
import { PermissionProvider } from '../contexts/PermissionContext'

const feedbackStore = vi.hoisted(() => ({
  votes: {} as Record<string, 'up' | 'down'>,
  calls: [] as Array<{ path: string; method: string; body?: Record<string, unknown> }>,
}))

vi.mock('../lib/streamClient', () => ({
  startStream: () => ({ abort: vi.fn(), getRunId: () => 'r1' }),
  StreamError: class extends Error {},
}))

vi.mock('../lib/jobsStream', () => ({
  startJobsStream: () => ({ abort: vi.fn() }),
  JobsStreamError: class extends Error {},
}))

vi.mock('../lib/sideTasksApi', () => ({
  getSideTasks: vi.fn(async () => []),
  setSideTaskStatus: vi.fn(),
}))

vi.mock('../lib/api', () => ({
  apiFetch: vi.fn(async (_cfg: unknown, path: string, opts?: { method?: string; body?: Record<string, unknown> }) => {
    const method = (opts?.method ?? 'GET').toUpperCase()
    feedbackStore.calls.push({ path, method, body: opts?.body })
    if (method === 'GET' && path === '/chat/sessions/s1/feedback') {
      return { votes: { ...feedbackStore.votes } }
    }
    const m = path.match(/^\/chat\/messages\/([^/]+)\/feedback$/)
    if (method === 'POST' && m && m[1]) {
      const id = decodeURIComponent(m[1])
      const vote = String(opts?.body?.vote ?? '')
      if (vote === '') delete feedbackStore.votes[id]
      else if (vote === 'up' || vote === 'down') feedbackStore.votes[id] = vote
      return { status: 'ok', vote }
    }
    return {}
  }),
  listSessions: vi.fn().mockResolvedValue([{ id: 's1', title: 'T', updated_at: '2026-12-04T10:00:00Z' }]),
  getSession: vi.fn().mockResolvedValue({
    etag: null,
    session: { id: 's1', title: 'T', updated_at: '2026-12-04T10:00:00Z' },
    messages: [
      { id: 'u-srv-1', role: 'user', created_at: '2026-12-04T10:00:00Z', content: [{ type: 'text', text: 'Hej' }] },
      { id: 'm-srv-42', role: 'assistant', created_at: '2026-12-04T10:00:05Z', content: [{ type: 'text', text: 'Her er svaret.' }] },
    ],
  }),
  createSession: vi.fn(),
  cancelRun: vi.fn(),
  whoami: vi.fn().mockResolvedValue({ user_id: 'bjorn', display_name: 'Bjørn', role: 'owner' }),
  pingServer: vi.fn().mockResolvedValue(20),
  getVisibleProviders: vi.fn().mockResolvedValue([]),
  getContextInfo: vi.fn().mockResolvedValue({ compact_at: 200000, run_compact_at: 240000 }),
  getModelContext: vi.fn().mockResolvedValue({ window: 1000000, compact_at: 200000, effective: 200000 }),
  getContextUsage: vi.fn().mockResolvedValue({ tokens: 0, compact_at: 130000, effective: 130000, compacting: false, compacted: false }),
  getSessionMilestones: vi.fn().mockResolvedValue({ milestones: [] }),
  getActiveRuns: vi.fn().mockResolvedValue([]),
  getActiveRunSessions: vi.fn().mockResolvedValue([]),
  warmSession: vi.fn().mockResolvedValue(undefined),
  followRun: vi.fn(() => ({ abort: vi.fn(), getOffset: () => 0, getRunId: () => null })),
  uploadAttachment: vi.fn(async () => ({ id: 'att-1' })),
  hentVentendeGodkendelse: vi.fn(async () => null),
  hentVentendeGodkendelseOveralt: vi.fn(async () => null),
  hentGenoptagelsesVarsel: vi.fn(async () => null),
  presencePing: vi.fn().mockResolvedValue(undefined),
  fetchPendingNotifications: vi.fn().mockResolvedValue([]),
  ackNotification: vi.fn().mockResolvedValue(undefined),
  steerRun: vi.fn().mockResolvedValue(undefined),
  getGitStatus: vi.fn().mockResolvedValue({ branch: 'main', dirty: 0, added: 0, removed: 0, is_git: true, link: 'ok' }),
  commitAllChanges: vi.fn().mockResolvedValue(undefined),
  createPullRequest: vi.fn().mockResolvedValue(undefined),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }

function renderChat() {
  return render(
    <SettingsProvider initialConfig={cfg}>
      <SessionProvider config={cfg}>
        <StreamProvider config={cfg}>
          <PermissionProvider>
            <PanelProvider defaultWidth={400}>
              <ChatView sessionId="s1" />
            </PanelProvider>
          </PermissionProvider>
        </StreamProvider>
      </SessionProvider>
    </SettingsProvider>,
  )
}

describe('ChatView message_feedback integration', () => {
  beforeEach(() => {
    localStorage.clear()
    feedbackStore.votes = {}
    feedbackStore.calls = []
  })

  it('sender stemme fra ChatView med {vote, session_id} uden user_id og genindlæser den fra serveren efter reload', async () => {
    const view = renderChat()
    expect(await screen.findByText('Her er svaret.')).toBeInTheDocument()

    const op = screen.getAllByRole('button', { name: 'Godt svar' })
    expect(op).toHaveLength(1)
    fireEvent.click(op[0]!)

    await waitFor(() => {
      const posts = feedbackStore.calls.filter((c) => c.method === 'POST' && c.path === '/chat/messages/m-srv-42/feedback')
      expect(posts).toHaveLength(1)
      const p0 = posts[0]!
      expect(p0.body).toEqual({ vote: 'up', session_id: 's1' })
      expect(p0.body).not.toHaveProperty('user_id')
    })

    // Simuler fuldt reload (unmount + remount) og bekræft at stemmen læses fra serveren
    view.unmount()
    renderChat()

    expect(await screen.findByText('Her er svaret.')).toBeInTheDocument()
    await waitFor(() => {
      const btn = screen.getByRole('button', { name: 'Fortryd tommel op' })
      expect(btn.getAttribute('aria-pressed')).toBe('true')
    })
  })
})
