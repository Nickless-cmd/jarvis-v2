import { beforeEach, describe, expect, it, vi } from 'vitest'

const apiFetch = vi.fn()
vi.mock('./api', () => ({ apiFetch: (...args: unknown[]) => apiFetch(...args) }))

import { hentSurfaceFeedback, sendSurfaceFeedback } from './feedbackApi'

const config = { apiBaseUrl: 'http://desk.test', authToken: 't' }

describe('surface feedback API (række 83)', () => {
  beforeEach(() => apiFetch.mockReset().mockResolvedValue({}))

  it('scoper stemmen til besked + flade og sender aldrig user_id', async () => {
    await sendSurfaceFeedback(config, 'm/1', 's-1', 'up', 'sess', 3)
    const [, url, opts] = apiFetch.mock.calls[0]!
    expect(url).toBe('/chat/messages/m%2F1/surface-feedback')
    expect(opts.method).toBe('POST')
    expect(opts.retries).toBe(0)
    expect(opts.body).toEqual({ surface_id: 's-1', vote: 'up', revision: 3, session_id: 'sess' })
    expect(opts.body).not.toHaveProperty('user_id')
  })

  it('læser kun gyldige up/down og dropper alt andet', async () => {
    apiFetch.mockResolvedValue({ votes: { m1: { a: 'up', b: 'meh', c: 'down' }, m2: 'x', m3: null } })
    expect(await hentSurfaceFeedback(config, 'sess')).toEqual({ m1: { a: 'up', c: 'down' } })
    expect(apiFetch.mock.calls[0]![1]).toBe('/chat/sessions/sess/surface-feedback')
  })

  it('tomt svar giver tomt kort', async () => {
    apiFetch.mockResolvedValue(undefined)
    expect(await hentSurfaceFeedback(config, 'sess')).toEqual({})
  })
})
