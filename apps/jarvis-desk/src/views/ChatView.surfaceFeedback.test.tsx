/**
 * ChatView integrationstest for acceptscenarie 83 (user feedback scoped).
 *
 * Beviser at den faktiske UI-komponentkæde (`ChatView` → `useFladeStemmer` →
 * `FladeStemmerContext` → `NativeRichBlock` → `FladeVaerktoejer`) kalder
 * `GET /chat/sessions/{id}/surface-feedback` én gang pr. session og
 * `POST /chat/messages/{id}/surface-feedback` ved klik, scoper to flader i
 * samme besked hver for sig (uden `user_id` og uden at røre besked-stemmen),
 * overlever reload og ruller ærligt tilbage ved fejl.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ChatView } from './ChatView'
import { SessionProvider } from '../contexts/SessionContext'
import { StreamProvider } from '../contexts/StreamContext'
import { SettingsProvider } from '../contexts/SettingsContext'
import { PanelProvider } from '../contexts/PanelContext'
import { PermissionProvider } from '../contexts/PermissionContext'

const store = vi.hoisted(() => ({
  surfaceVotes: {} as Record<string, Record<string, 'up' | 'down'>>,
  calls: [] as Array<{ path: string; method: string; body?: Record<string, unknown> }>,
  failNextSurfacePost: false,
  toFlader: [
    'Her er to flader i samme svar:',
    '',
    '```jarvis-ui',
    JSON.stringify({ type: 'stats', title: 'Nøgletal', items: [{ label: 'Fart', value: '42' }] }),
    '```',
    '',
    '```jarvis-ui',
    JSON.stringify({
      type: 'comparison',
      title: 'Sammenligning',
      columns: ['A', 'B'],
      rows: [{ label: 'Pris', values: ['10', '20'] }],
    }),
    '```',
  ].join('\n'),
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
    store.calls.push({ path, method, body: opts?.body })
    if (method === 'GET' && path === '/chat/sessions/s1/surface-feedback') {
      const kopi: Record<string, Record<string, 'up' | 'down'>> = {}
      for (const [mid, per] of Object.entries(store.surfaceVotes)) kopi[mid] = { ...per }
      return { votes: kopi }
    }
    const sm = path.match(/^\/chat\/messages\/([^/]+)\/surface-feedback$/)
    if (method === 'POST' && sm && sm[1]) {
      if (store.failNextSurfacePost) {
        store.failNextSurfacePost = false
        throw new Error('serverfejl')
      }
      const mid = decodeURIComponent(sm[1])
      const sid = String(opts?.body?.surface_id ?? '')
      const vote = String(opts?.body?.vote ?? '')
      const per = { ...(store.surfaceVotes[mid] ?? {}) }
      if (vote === '') delete per[sid]
      else if (vote === 'up' || vote === 'down') per[sid] = vote
      if (Object.keys(per).length > 0) store.surfaceVotes[mid] = per
      else delete store.surfaceVotes[mid]
      return { status: 'ok', surface_id: sid, vote }
    }
    if (method === 'GET' && path === '/chat/sessions/s1/feedback') return { votes: {} }
    return {}
  }),
  listSessions: vi.fn().mockResolvedValue([{ id: 's1', title: 'T', updated_at: '2026-12-18T10:00:00Z' }]),
  getSession: vi.fn().mockResolvedValue({
    etag: null,
    session: { id: 's1', title: 'T', updated_at: '2026-12-18T10:00:00Z' },
    messages: [
      { id: 'u-srv-1', role: 'user', created_at: '2026-12-18T10:00:00Z', content: [{ type: 'text', text: 'Vis data' }] },
      { id: 'm-srv-42', role: 'assistant', created_at: '2026-12-18T10:00:05Z', content: [{ type: 'text', text: store.toFlader }] },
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

describe('ChatView flade-scopet feedback (række 83)', () => {
  beforeEach(() => {
    localStorage.clear()
    store.surfaceVotes = {}
    store.calls = []
    store.failNextSurfacePost = false
  })

  it('scoper stemmer pr. flade i samme besked, rører ikke besked-stemmen og overlever reload', async () => {
    const view = renderChat()
    expect(await screen.findByText('Nøgletal')).toBeInTheDocument()
    expect(await screen.findByText('Sammenligning')).toBeInTheDocument()

    // Én session-GET, aldrig én pr. flade
    await waitFor(() => {
      const gets = store.calls.filter((c) => c.method === 'GET' && c.path === '/chat/sessions/s1/surface-feedback')
      expect(gets).toHaveLength(1)
    })

    const opKnapper = screen.getAllByRole('button', { name: 'Nyttig flade' })
    const nedKnapper = screen.getAllByRole('button', { name: 'Mindre nyttig flade' })
    expect(opKnapper).toHaveLength(2)
    expect(nedKnapper).toHaveLength(2)

    // Stem op på flade 1 (stats) og ned på flade 2 (comparison)
    fireEvent.click(opKnapper[0]!)
    fireEvent.click(nedKnapper[1]!)

    await waitFor(() => {
      const posts = store.calls.filter((c) => c.method === 'POST' && c.path === '/chat/messages/m-srv-42/surface-feedback')
      expect(posts).toHaveLength(2)
    })

    const posts = store.calls.filter((c) => c.method === 'POST' && c.path === '/chat/messages/m-srv-42/surface-feedback')
    expect(posts[0]!.body).toMatchObject({ vote: 'up', session_id: 's1', revision: 0, surface_type: 'stats' })
    expect(posts[1]!.body).toMatchObject({ vote: 'down', session_id: 's1', revision: 0, surface_type: 'comparison' })
    expect(posts[0]!.body?.surface_id).toBeTruthy()
    expect(posts[1]!.body?.surface_id).toBeTruthy()
    expect(posts[0]!.body?.surface_id).not.toBe(posts[1]!.body?.surface_id)
    expect(posts[0]!.body).not.toHaveProperty('user_id')
    expect(posts[1]!.body).not.toHaveProperty('user_id')

    // Beskedens egen feedback-rute blev aldrig rørt
    expect(store.calls.filter((c) => c.path.endsWith('/feedback') && c.method === 'POST')).toEqual([])

    // Reload: unmount + remount skal genskabe begge flade-stemmer uafhængigt
    view.unmount()
    renderChat()
    expect(await screen.findByText('Nøgletal')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Fortryd nyttig flade' })).toHaveAttribute('aria-pressed', 'true')
      expect(screen.getByRole('button', { name: 'Fortryd mindre nyttig flade' })).toHaveAttribute('aria-pressed', 'true')
    })

    // Fortryd flade 1 -> flade 2 bevarer sin stemme
    fireEvent.click(screen.getByRole('button', { name: 'Fortryd nyttig flade' }))
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: 'Fortryd nyttig flade' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Fortryd mindre nyttig flade' })).toHaveAttribute('aria-pressed', 'true')
    })
  })

  it('ruller tilbage og melder fejl når serveren afviser flade-stemmen', async () => {
    renderChat()
    expect(await screen.findByText('Nøgletal')).toBeInTheDocument()
    store.failNextSurfacePost = true

    const opKnapper = screen.getAllByRole('button', { name: 'Nyttig flade' })
    fireEvent.click(opKnapper[0]!)

    expect(await screen.findByText('Kunne ikke gemme flade-stemme.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nyttig flade' })[0]).toHaveAttribute('aria-pressed', 'false')
  })
})
