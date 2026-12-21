/**
 * Flade-scopet feedback (række 83) — hook-niveau.
 *
 * Testen hed tidligere ChatView.surfaceFeedback.test.tsx og klikkede på
 * «Nyttig flade»/«Mindre nyttig flade» i den gamle værktøjslinje. Den
 * værktøjslinje (FladeVaerktoejer) blev fjernet fra NativeRichBlock i 64bc34ace
 * (tillæg: «Fjern kun den beskrevne gamle hovermenu»), så knapperne findes ikke
 * længere. Logikken der bærer række 83 — én GET pr. session, én POST pr.
 * (besked, flade), uafhængige flader i samme besked, ærlig tilbagerulning ved
 * fejl og reload fra serveren — bor i `useFladeStemmer`, som ChatView/CodeView
 * stadig kalder. Testen måler den direkte.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, renderHook, waitFor } from '@testing-library/react'
import { useFladeStemmer } from './useFladeStemmer'

const store = vi.hoisted(() => ({
  surfaceVotes: {} as Record<string, Record<string, 'up' | 'down'>>,
  calls: [] as Array<{ path: string; method: string; body?: Record<string, unknown> }>,
  failNextSurfacePost: false,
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
    return {}
  }),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }

function mount() {
  return renderHook(() => useFladeStemmer(cfg, 's1'))
}

describe('useFladeStemmer — flade-scopet feedback (række 83)', () => {
  beforeEach(() => {
    store.surfaceVotes = {}
    store.calls = []
    store.failNextSurfacePost = false
  })

  it('henter én gang pr. session og scoper stemmer pr. flade uden user_id', async () => {
    const { result } = mount()
    await waitFor(() => {
      const gets = store.calls.filter((c) => c.method === 'GET' && c.path === '/chat/sessions/s1/surface-feedback')
      expect(gets).toHaveLength(1)
    })

    await act(async () => {
      await result.current.stem('m-srv-42', 'flade-0', 'up', 0, 'stats')
      await result.current.stem('m-srv-42', 'flade-1', 'down', 0, 'comparison')
    })

    const posts = store.calls.filter((c) => c.method === 'POST' && c.path === '/chat/messages/m-srv-42/surface-feedback')
    expect(posts).toHaveLength(2)
    expect(posts[0]!.body).toMatchObject({ vote: 'up', session_id: 's1', revision: 0, surface_type: 'stats', surface_id: 'flade-0' })
    expect(posts[1]!.body).toMatchObject({ vote: 'down', session_id: 's1', revision: 0, surface_type: 'comparison', surface_id: 'flade-1' })
    expect(posts[0]!.body).not.toHaveProperty('user_id')
    expect(posts[1]!.body).not.toHaveProperty('user_id')
    expect(result.current.votes['m-srv-42']).toEqual({ 'flade-0': 'up', 'flade-1': 'down' })
  })

  it('overlever reload: en ny mount genskaber stemmerne fra serveren', async () => {
    store.surfaceVotes = { 'm-srv-42': { 'flade-0': 'up', 'flade-1': 'down' } }
    const { result } = mount()
    await waitFor(() => {
      expect(result.current.votes['m-srv-42']).toEqual({ 'flade-0': 'up', 'flade-1': 'down' })
    })
  })

  it('ruller tilbage og returnerer false når serveren afviser', async () => {
    const { result } = mount()
    await waitFor(() => expect(store.calls.some((c) => c.method === 'GET')).toBe(true))
    store.failNextSurfacePost = true
    let ok = true
    await act(async () => { ok = await result.current.stem('m-srv-42', 'flade-0', 'up', 0, 'stats') })
    expect(ok).toBe(false)
    expect(result.current.votes['m-srv-42']?.['flade-0']).toBeUndefined()
  })
})
