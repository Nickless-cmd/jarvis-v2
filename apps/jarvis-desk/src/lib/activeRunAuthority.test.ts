import { afterEach, expect, it, vi } from 'vitest'
import { getActiveRunSessions } from './api'
import { __resetSharedRead } from './sharedRead'

const config = { apiBaseUrl: 'http://localhost', authToken: 'one' }
const answer = (value: unknown) => new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } })
afterEach(() => { vi.unstubAllGlobals(); __resetSharedRead() })

it.each([{ degraded: true, sessions: [], session_ids: [] }, {}, { sessions: [{}] }])(
  'never interprets an unconfirmed read as idle or caches it: %j', async payload => {
    const fetch = vi.fn().mockResolvedValueOnce(answer(payload)).mockResolvedValueOnce(answer({ sessions: [] }))
    vi.stubGlobal('fetch', fetch)
    await expect(getActiveRunSessions(config)).rejects.toThrow()
    await expect(getActiveRunSessions(config)).resolves.toEqual([])
    expect(fetch).toHaveBeenCalledTimes(2)
  })

it('isolates even in-flight reads between logins at the same address', async () => {
  let finish!: (value: Response) => void
  const fetch = vi.fn().mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    .mockResolvedValueOnce(answer({ session_ids: ['other'] }))
  vi.stubGlobal('fetch', fetch)
  const first = getActiveRunSessions(config)
  const next = { ...config, authToken: 'two' }
  const second = getActiveRunSessions(next)
  finish(answer({ sessions: [] }))
  await first
  expect((await second)[0]?.session_id).toBe('other')
  expect((await getActiveRunSessions(next))[0]?.session_id).toBe('other')
  expect(fetch).toHaveBeenCalledTimes(2)
})
