import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { erVisning, hentVisning, saetStandardVisning, saetVisning, standardVisning } from './visning'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))
const c = {} as any

describe('visning', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  afterEach(() => localStorage.clear())
  it('accepts only the three view modes and defaults invalid storage', () => {
    expect(erVisning('thinking')).toBe(true); expect(erVisning('wide')).toBe(false)
    localStorage.setItem('jarvis-desk:visning-standard', 'wide'); expect(standardVisning()).toBe('normal')
    saetStandardVisning('verbose'); expect(standardVisning()).toBe('verbose')
  })
  it('normalizes unknown server views and encodes writes', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ view: 'wide' } as any).mockResolvedValueOnce(undefined as any)
    expect(await hentVisning(c, 'a/b')).toBe('normal'); await saetVisning(c, 'a/b', 'thinking')
    expect(apiFetch).toHaveBeenLastCalledWith(c, '/chat/sessions/a%2Fb/view', { method: 'PUT', body: { view: 'thinking' } })
  })
})
