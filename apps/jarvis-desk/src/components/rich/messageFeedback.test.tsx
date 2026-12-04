/**
 * Stemme-indgang i Desk for `message_feedback`.
 *
 * Beviser hele kæden i klienten mod den rigtige `apiFetch` → `fetch`:
 *  1. Assistent-beskeden har op/ned-knapper (bruger-beskeden har dem IKKE).
 *  2. Klik sender POST `/chat/messages/{message_id}/feedback` med præcis
 *     `{ vote, session_id }` — og ALDRIG `user_id` fra klienten.
 *  3. Nyt klik på samme knap sender `vote: ""` (fortryd/toggle).
 *  4. Ved reload (frisk mount) læses stemmen tilbage fra serveren via
 *     GET `/chat/sessions/{session_id}/feedback`.
 *  5. Fejler serveren, ruller knappen tilbage og melder fejl i stedet for at lyve.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MessageRow } from './MessageRow'
import { useBeskedStemmer } from '../../hooks/useBeskedStemmer'
import type { ApiConfig } from '../../lib/api'

const cfg: ApiConfig = { apiBaseUrl: 'http://desk.test', authToken: null }

function FakeSamtale({ sessionId }: { sessionId: string }) {
  const stemmer = useBeskedStemmer(cfg, sessionId)
  return (
    <div>
      <MessageRow
        presentation="chat"
        role="user"
        blocks={[{ type: 'text', text: 'Bruger-spørgsmål' }]}
        density="compact"
        streaming={false}
        beskedId="msg-u1"
        sessionId={sessionId}
        vote={stemmer.votes['msg-u1'] ?? null}
        onVote={stemmer.stem}
      />
      <MessageRow
        presentation="chat"
        role="assistant"
        blocks={[{ type: 'text', text: 'Assistent-svar' }]}
        density="compact"
        streaming={false}
        beskedId="msg-a1"
        sessionId={sessionId}
        vote={stemmer.votes['msg-a1'] ?? null}
        onVote={stemmer.stem}
      />
    </div>
  )
}

interface CapturedCall {
  url: string
  method: string
  body: Record<string, unknown> | null
}

function makeFakeServer(initialVotes: Record<string, 'up' | 'down'> = {}, failPost = false) {
  const store: Record<string, 'up' | 'down'> = { ...initialVotes }
  const calls: CapturedCall[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    const body = typeof init?.body === 'string' ? (JSON.parse(init.body) as Record<string, unknown>) : null
    calls.push({ url, method, body })

    if (method === 'GET' && /\/chat\/sessions\/[^/]+\/feedback$/.test(url)) {
      return new Response(JSON.stringify({ votes: { ...store } }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    const postMatch = url.match(/\/chat\/messages\/([^/]+)\/feedback$/)
    if (method === 'POST' && postMatch && postMatch[1]) {
      if (failPost) {
        return new Response(JSON.stringify({ detail: 'serverfejl' }), {
          status: 500,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      const messageId = decodeURIComponent(postMatch[1])
      const vote = String(body?.vote ?? '')
      if (vote === '') delete store[messageId]
      else if (vote === 'up' || vote === 'down') store[messageId] = vote
      return new Response(JSON.stringify({ status: 'ok', vote }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    return new Response(JSON.stringify({ detail: 'not found' }), { status: 404 })
  })
  return { store, calls, fetchMock }
}

describe('message_feedback stemme-indgang i Desk', () => {
  const origFetch = globalThis.fetch

  beforeEach(() => {
    vi.restoreAllMocks()
  })

  afterEach(() => {
    globalThis.fetch = origFetch
  })

  it('viser op/ned kun på assistent-svar og sender {vote, session_id} uden user_id til POST /chat/messages/{id}/feedback', async () => {
    const server = makeFakeServer()
    globalThis.fetch = server.fetchMock as unknown as typeof fetch

    render(<FakeSamtale sessionId="sess-42" />)

    // Kun én op-knap og én ned-knap: bruger-beskeden må IKKE have dem.
    const upButtons = screen.getAllByRole('button', { name: 'Godt svar' })
    const downButtons = screen.getAllByRole('button', { name: 'Dårligt svar' })
    expect(upButtons).toHaveLength(1)
    expect(downButtons).toHaveLength(1)

    // 1. Klik tommel op
    fireEvent.click(upButtons[0]!)
    await waitFor(() => {
      const posts = server.calls.filter((c) => c.method === 'POST')
      expect(posts).toHaveLength(1)
      const p0 = posts[0]!
      expect(p0.url).toBe('http://desk.test/chat/messages/msg-a1/feedback')
      expect(p0.body).toEqual({ vote: 'up', session_id: 'sess-42' })
      expect(p0.body).not.toHaveProperty('user_id')
    })
    expect(screen.getByRole('button', { name: 'Fortryd tommel op' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('button', { name: 'Dårligt svar' }).getAttribute('aria-pressed')).toBe('false')

    // 2. Klik på samme knap igen → fortryder med tom vote
    fireEvent.click(screen.getByRole('button', { name: 'Fortryd tommel op' }))
    await waitFor(() => {
      const posts = server.calls.filter((c) => c.method === 'POST')
      expect(posts).toHaveLength(2)
      const p1 = posts[1]!
      expect(p1.url).toBe('http://desk.test/chat/messages/msg-a1/feedback')
      expect(p1.body).toEqual({ vote: '', session_id: 'sess-42' })
      expect(p1.body).not.toHaveProperty('user_id')
    })
    expect(screen.getByRole('button', { name: 'Godt svar' }).getAttribute('aria-pressed')).toBe('false')
    expect(server.store).toEqual({})

    // 3. Klik tommel ned
    fireEvent.click(screen.getByRole('button', { name: 'Dårligt svar' }))
    await waitFor(() => {
      const posts = server.calls.filter((c) => c.method === 'POST')
      expect(posts).toHaveLength(3)
      const p2 = posts[2]!
      expect(p2.body).toEqual({ vote: 'down', session_id: 'sess-42' })
      expect(p2.body).not.toHaveProperty('user_id')
    })
    expect(screen.getByRole('button', { name: 'Fortryd tommel ned' }).getAttribute('aria-pressed')).toBe('true')
  })

  it('læser stemmen tilbage fra serveren efter fuldt reload (ikke kun lokalt state)', async () => {
    const server = makeFakeServer()
    globalThis.fetch = server.fetchMock as unknown as typeof fetch

    const first = render(<FakeSamtale sessionId="sess-reload" />)
    fireEvent.click(screen.getByRole('button', { name: 'Godt svar' }))
    await waitFor(() => expect(server.store['msg-a1']).toBe('up'))

    // Simuler reload: unmount fuldstændigt så alt lokalt React-state forsvinder.
    first.unmount()

    render(<FakeSamtale sessionId="sess-reload" />)
    await waitFor(() => {
      const gets = server.calls.filter((c) => c.method === 'GET' && c.url.endsWith('/chat/sessions/sess-reload/feedback'))
      expect(gets.length).toBeGreaterThanOrEqual(2)
      expect(screen.getByRole('button', { name: 'Fortryd tommel op' }).getAttribute('aria-pressed')).toBe('true')
    })
    expect(screen.getByRole('button', { name: 'Fortryd tommel op' }).className).toContain('active')
  })

  it('ruller tilbage og viser fejl hvis serveren afviser stemmen', async () => {
    const server = makeFakeServer({}, true)
    globalThis.fetch = server.fetchMock as unknown as typeof fetch

    render(<FakeSamtale sessionId="sess-err" />)
    fireEvent.click(screen.getByRole('button', { name: 'Godt svar' }))

    expect(await screen.findByText('Kunne ikke gemme stemme')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Godt svar' }).getAttribute('aria-pressed')).toBe('false')
  })
})
