import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { fladeBinds, gemFladeRevision, hentFladeRevision, listFladeRevisioner } from './fladeRevision'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))
const c = {} as any
const identitet = { sessionId: 's', beskedId: 'b', instans: 'i' }

describe('fladeRevision', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  it('sorts bind names deterministically', () => expect(fladeBinds({ z: 1, a: 2 })).toBe('a,z'))
  it('fails closed on missing identity and reports unavailability', async () => {
    const unavailable = vi.fn(); expect(await gemFladeRevision(c, 'card', {}, { identitet: { ...identitet, sessionId: ' ' }, onUtilgaengelig: unavailable })).toBeNull()
    expect(unavailable).toHaveBeenCalledOnce(); expect(apiFetch).not.toHaveBeenCalled()
  })
  it('distinguishes conflicts from other save failures', async () => {
    const conflict = vi.fn(); const unavailable = vi.fn(); vi.mocked(apiFetch).mockImplementationOnce(() => { throw { statusCode: 409 } }).mockImplementationOnce(() => { throw new Error('offline') })
    await gemFladeRevision(c, 'card', {}, { identitet, onKonflikt: conflict, onUtilgaengelig: unavailable })
    await gemFladeRevision(c, 'card', {}, { identitet, onKonflikt: conflict, onUtilgaengelig: unavailable })
    expect(conflict).toHaveBeenCalledOnce(); expect(unavailable).toHaveBeenCalledOnce()
  })
  it('returns safe fallbacks for unavailable reads and lists', async () => {
    vi.mocked(apiFetch).mockImplementationOnce(() => { throw new Error('x') }).mockImplementationOnce(() => { throw new Error('x') })
    expect(await hentFladeRevision(c, 'card', 'a', { identitet })).toBeNull()
    expect(await listFladeRevisioner(c, 'card', 'a', { identitet })).toEqual([])
    expect(await listFladeRevisioner(c, 'card', '', { identitet })).toEqual([])
  })
})
