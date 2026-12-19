import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { bindSessionProjekt, hentSessionProjekt, listProjekter } from './projektApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))

describe('projektApi', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  it('normalizes projects and uses ids as missing names', async () => {
    vi.mocked(apiFetch).mockResolvedValue({ projects: [{ id: 'p', files: [{ name: 'a', size_bytes: 2 }] }] } as any)
    expect(await listProjekter({} as any)).toEqual([{ id: 'p', navn: 'p', beskrivelse: undefined, materiale: [{ navn: 'a', size_bytes: 2 }] }])
  })
  it('rejects malformed project collections', async () => {
    vi.mocked(apiFetch).mockResolvedValue({} as any); await expect(listProjekter({} as any)).rejects.toThrow('Uventet svar')
  })
  it('encodes session ids and preserves explicit null binding', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({} as any).mockResolvedValueOnce({} as any); const c = {} as any
    expect(await hentSessionProjekt(c, 'a/b')).toBeNull(); await bindSessionProjekt(c, 'a/b', null)
    expect(apiFetch).toHaveBeenLastCalledWith(c, '/chat/sessions/a%2Fb/project', { method: 'PUT', body: { project_id: null } })
  })
})
