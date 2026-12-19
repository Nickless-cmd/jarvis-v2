import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { searchSessions } from './sessionSearchApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))

describe('searchSessions', () => {
  it('encodes the query, applies default limit, and falls back to empty', async () => {
    vi.mocked(apiFetch).mockResolvedValue({} as any); const config = {} as any
    expect(await searchSessions(config, 'a/b ?')).toEqual([])
    expect(apiFetch).toHaveBeenCalledWith(config, '/chat/sessions/search?q=a%2Fb%20%3F&limit=30')
  })
})
