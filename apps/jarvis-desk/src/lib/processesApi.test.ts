import { describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { listProcesses, removeProcess, stopProcess, varighed } from './processesApi'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))

describe('processesApi', () => {
  it.each([[-2, '0s'], [9.9, '9s'], [61, '1m 01s'], [104434, '29t 00m 34s']])('formats %s seconds', (n, out) => expect(varighed(n)).toBe(out))
  it('falls back to an empty list and encodes process mutations', async () => {
    vi.mocked(apiFetch).mockResolvedValue({} as any); const c = {} as any
    expect(await listProcesses(c)).toEqual([]); await stopProcess(c, 'a/b'); await removeProcess(c, 'a/b')
    expect(apiFetch).toHaveBeenNthCalledWith(2, c, '/api/processes/a%2Fb/stop', { method: 'POST' })
    expect(apiFetch).toHaveBeenNthCalledWith(3, c, '/api/processes/a%2Fb', { method: 'DELETE' })
  })
})
