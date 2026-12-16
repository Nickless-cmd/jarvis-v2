import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { fetchPresenceState } from './presenceApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))

describe('fetchPresenceState', () => {
  it('uses bounded retry settings and returns the state', async () => {
    const state = { valence: 'rolig', self: {} } as any; vi.mocked(apiFetch).mockResolvedValue(state)
    expect(await fetchPresenceState({} as any)).toBe(state)
    expect(apiFetch).toHaveBeenCalledWith({}, '/presence/state', { timeoutMs: 6000, retries: 1 })
  })
  it('degrades transport failures to null', async () => {
    vi.mocked(apiFetch).mockRejectedValue(new Error('x')); expect(await fetchPresenceState({} as any)).toBeNull()
  })
})
