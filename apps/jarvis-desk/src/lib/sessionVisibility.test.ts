import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { hentRemoteVisible, saetRemoteVisible } from './sessionVisibility'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))
const config = {} as any

describe('sessionVisibility', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  it('fails closed without configuration or a nonblank id', async () => {
    expect(await hentRemoteVisible(undefined, 's')).toBeNull(); expect(await saetRemoteVisible(config, ' ', true)).toBeNull(); expect(apiFetch).not.toHaveBeenCalled()
  })
  it('encodes ids and treats only literal true as visible', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ visible: true } as any).mockResolvedValueOnce({ visible: 1 } as any)
    expect(await hentRemoteVisible(config, ' a/b ')).toBe(true)
    expect(apiFetch).toHaveBeenCalledWith(config, '/chat/sessions/a%2Fb/remote-visible')
    expect(await saetRemoteVisible(config, 's', false)).toBe(false)
  })
  it('returns null on transport failure', async () => {
    vi.mocked(apiFetch).mockImplementationOnce(() => { throw new Error('offline') }); expect(await hentRemoteVisible(config, 's')).toBeNull()
  })
})
