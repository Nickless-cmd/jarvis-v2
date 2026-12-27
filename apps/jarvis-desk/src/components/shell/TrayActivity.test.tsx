import { afterEach, expect, it, vi } from 'vitest'
import { act, render } from '@testing-library/react'
import { TrayActivity, trayCounts } from './TrayActivity'
import { StreamContext, type StreamContextValue } from '../../contexts/StreamContext'
import { lavVaerdiLager } from '../../lib/vaerdiLager'
import { __resetSharedRead } from '../../lib/sharedRead'

const run = { run_id: 'local', session_id: 's1', status: 'working', kind: 'samtale' }
const agent = { agent_id: 'a', run_id: 'agent', bucket: 'active' as const }
const snapshot = {
  sessions: [run],
  activity: [{ run_id: 'local', autonomous: false }, { run_id: 'wake', autonomous: true }],
}

it('counts two runs in one session, deduplicates own work and excludes waiting and finished agents', () => {
  const counts = trayCounts({
    runs: snapshot,
    agents: [agent, agent, { ...agent, run_id: 'b', bucket: 'done' },
      { ...agent, run_id: 'c', bucket: 'waiting_for_approval' }],
    uncertain: false,
  }, 'local')
  expect(counts).toEqual({ runs: 1, autonomous: 1, agents: 1, uncertain: false })
})

it('supports legacy session-only observations without inventing run IDs', () => {
  const row = { ...run, kind: 'autonom', run_id: '' }
  expect(trayCounts({ runs: { sessions: [row, row], activity: undefined }, agents: [], uncertain: false }, null))
    .toEqual({ runs: 0, autonomous: 1, agents: 0, uncertain: false })
})

const cfg = { apiBaseUrl: 'http://localhost', authToken: 'one' }
const store = lavVaerdiLager({ status: 'idle', activeRunId: null } as StreamContextValue)
const view = (token: string | null) => <StreamContext.Provider value={store}>
  <TrayActivity config={{ ...cfg, authToken: token }} />
</StreamContext.Provider>
const response = (data: unknown) => new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } })
const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); __resetSharedRead() })

it('keeps global activity independent of the cancel channel, releases on last exit and ignores stale logout reads', async () => {
  vi.useFakeTimers()
  const send = vi.fn(async (_value: unknown) => {})
  const cancel = vi.fn()
  vi.stubGlobal('jarvisDesk', { setTrayActivity: send, setActiveRun: cancel })
  let stage = 0
  let finish!: (r: Response) => void
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (String(url).includes('/chat/active-runs')) {
      if (stage === 3) return new Promise<Response>(resolve => { finish = resolve })
      return response(stage === 0 ? snapshot : { sessions: [] })
    }
    return response({ status: 'ok', agents: stage < 2 ? [agent] : [] })
  }))
  const mounted = render(view('one'))
  await tick(0)
  expect(send).toHaveBeenLastCalledWith({ runs: 1, autonomous: 1, agents: 1, uncertain: false })
  stage++
  await tick(4000)
  expect(send).toHaveBeenLastCalledWith({ runs: 0, autonomous: 0, agents: 1, uncertain: false })
  stage++
  await tick(4000)
  expect(send).toHaveBeenLastCalledWith({ runs: 0, autonomous: 0, agents: 0, uncertain: false })
  stage++
  await tick(10000)
  mounted.rerender(view(null))
  finish(response(snapshot))
  await tick(15000)
  expect(send).toHaveBeenLastCalledWith(null)
  expect(cancel).not.toHaveBeenCalled()
  expect(JSON.stringify(send.mock.calls)).not.toContain('local')
})

it('adds no tray traffic to a browser without the bridge', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  render(view('one'))
  expect(fetch).not.toHaveBeenCalled()
})
