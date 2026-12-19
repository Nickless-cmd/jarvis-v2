import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { listProjectFiles } from './projectApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))

describe('listProjectFiles', () => {
  it('encodes roots, applies timeout, and returns an empty fallback', async () => {
    vi.mocked(apiFetch).mockResolvedValue({} as any); const c = {} as any
    expect(await listProjectFiles(c, '/a b', 12)).toEqual([])
    expect(apiFetch).toHaveBeenCalledWith(c, '/api/project/list?root=%2Fa%20b&limit=12', { timeoutMs: 20_000 })
  })
})
