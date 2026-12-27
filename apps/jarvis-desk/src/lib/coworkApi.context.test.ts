import { afterEach, expect, it, vi } from 'vitest'
import { getKontekst } from './coworkApi'

const cfg = { apiBaseUrl: 'http://example.test', authToken: null }
afterEach(() => vi.unstubAllGlobals())

it('requests only an explicit conversation and projects the measured names and counts', async () => {
  const measured = {
    session_id: 'a/b', har_data: true, filer: ['a/A.md'], udeladt: ['c/A.md'], kilder: ['memory'],
    tegn: 450, dele: 3,
  }
  const fetchMock = vi.fn().mockResolvedValue(Response.json({
    ...measured, run_id: 'unverified', content: 'private', filer: [...measured.filer, null, {}, ' '],
  }))
  vi.stubGlobal('fetch', fetchMock)
  await expect(getKontekst(cfg, ' ')).rejects.toThrow()
  expect(fetchMock).not.toHaveBeenCalled()
  await expect(getKontekst(cfg, 'a/b')).resolves.toEqual(measured)
  expect(fetchMock).toHaveBeenCalledWith('http://example.test/workbench/context?session_id=a%2Fb', expect.anything())
})

it.each([undefined, 'wrong'])('rejects an unbound context response (%s)', async session_id => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ session_id, har_data: true, filer: ['other.md'] })))
  await expect(getKontekst(cfg, 'active')).rejects.toMatchObject({ retryable: false })
})
