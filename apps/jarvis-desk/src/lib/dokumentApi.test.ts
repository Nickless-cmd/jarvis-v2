import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { foreslaaFortsaettelse, listDokumenter, opretDokument, opdaterDokument, udgivDokument } from './dokumentApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))
const c = {} as any

describe('dokumentApi', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  it('normalizes missing document fields', async () => {
    vi.mocked(apiFetch).mockResolvedValue({ documents: [{ id: 'd' }] } as any)
    expect(await listDokumenter(c, 's')).toEqual([{ id: 'd', sessionId: '', titel: '', tekst: '', contentType: 'text/markdown', version: 1, opdateret: '' }])
  })
  it('rejects missing document payloads from create and update', async () => {
    vi.mocked(apiFetch).mockResolvedValue({} as any)
    await expect(opretDokument(c, 's', 't', 'x')).rejects.toThrow('oprettelse')
    await expect(opdaterDokument(c, 'd', 'x', 2)).rejects.toThrow('opdatering')
  })
  it('trims suggestions and validates publish URLs', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ forslag: '  næste  ' } as any).mockResolvedValueOnce({} as any)
    expect(await foreslaaFortsaettelse(c, 'd')).toBe('næste')
    await expect(udgivDokument(c, 'd')).rejects.toThrow('udgivelse')
  })
})
