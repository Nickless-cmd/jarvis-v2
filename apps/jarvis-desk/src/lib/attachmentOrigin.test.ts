import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchBlobWithAuth } from './api'

const config = { apiBaseUrl: 'https://api.example/', authToken: 'private-token' } as never
afterEach(() => vi.unstubAllGlobals())

describe('credentialed attachment fetch', () => {
  it.each(['https://evil.example/x', '//evil.example/x', 'https://api.example.evil.example/x', 'https://user:pass@api.example/x'])('does not send credentials to %s', async (url) => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    await expect(fetchBlobWithAuth(config, url)).rejects.toThrow()
    expect(fetch).not.toHaveBeenCalled()
  })
  it('uses the configured origin and rejects redirects', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(['ok']) })
    vi.stubGlobal('fetch', fetch)
    await fetchBlobWithAuth(config, '/attachments/media/a')
    expect(fetch).toHaveBeenCalledWith('https://api.example/attachments/media/a', expect.objectContaining({ redirect: 'error' }))
  })
})
