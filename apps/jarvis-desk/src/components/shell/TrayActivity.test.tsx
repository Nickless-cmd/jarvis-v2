import { afterEach, beforeEach, expect, it, vi } from 'vitest'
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
let sockets: WebSocket[]
beforeEach(() => {
  sockets = []
  vi.stubGlobal('WebSocket', class {
    constructor() { sockets.push(this as unknown as WebSocket) }
    close() {}
  })
})
const hint = (kind: string) => sockets.at(-1)!.onmessage!(new MessageEvent('message', {
  data: JSON.stringify({ kind, payload: { run_id: 'untrusted', agent_id: 'untrusted' } }),
}))
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); __resetSharedRead() })

it.each([true, false])('sees short wakeups and agents between polls (active=%s) without trusting event data', async initial => {
  vi.useFakeTimers()
  const send = vi.fn(async (_v: unknown) => {})
  const cancel = vi.fn()
  vi.stubGlobal('jarvisDesk', { setTrayActivity: send, setActiveRun: cancel })
  let wakeup = false, running = false
  const reads = { runs: 0, agents: 0 }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (String(url).includes('/chat/active-runs')) {
      reads.runs++
      return response({ sessions: initial ? [run] : [], activity: wakeup ? [snapshot.activity[1]] : [] })
    }
    reads.agents++
    return response({ status: 'ok', agents: running ? [agent] : [] })
  }))
  const mounted = render(view('one'))
  await tick(500)
  expect(sockets).toHaveLength(1)
  hint('runtime.tick')
  hint('agent.tool_round')
  expect(reads).toEqual({ runs: 1, agents: 1 })
  wakeup = running = true
  hint('runtime.visible_run_started')
  for (let n = 0; n < 50; n++) hint('notifikation.agent')
  await tick(1000)
  const runs = initial ? 1 : 0
  expect(send).toHaveBeenLastCalledWith({ runs, autonomous: 1, agents: 1, uncertain: false })
  expect(reads).toEqual({ runs: 2, agents: 2 })
  await tick(initial ? 1000 : 7000)
  wakeup = false
  hint('runtime.visible_run_completed')
  await tick(0)
  expect(send).toHaveBeenLastCalledWith({ runs, autonomous: 0, agents: 1, uncertain: false })
  running = false
  hint('notifikation.agent')
  await tick(1000)
  expect(send).toHaveBeenLastCalledWith({ runs, autonomous: 0, agents: 0, uncertain: false })
  expect(reads).toEqual({ runs: 3, agents: 3 })
  await tick(500)
  // The regular poll can reuse the two recent event reads.
  expect(reads).toEqual({ runs: 3, agents: 3 })
  await tick(initial ? 4000 : 10000)
  expect(reads).toEqual({ runs: 4, agents: 4 })
  expect(cancel).not.toHaveBeenCalled()
  hint('runtime.visible_run_started')
  await tick(1000)
  expect(send).toHaveBeenLastCalledWith({ runs, autonomous: 0, agents: 0, uncertain: false })
  mounted.unmount()
})

it('rechecks after a hint overtakes a request and ignores late frames from a retired login', async () => {
  vi.useFakeTimers()
  const send = vi.fn(async (_v: unknown) => {})
  vi.stubGlobal('jarvisDesk', { setTrayActivity: send })
  let release!: (value: Response) => void
  let first = true
  const fetch = vi.fn(async (url: string) => {
    if (!String(url).includes('/chat/active-runs')) return response({ status: 'ok', agents: [] })
    if (first) {
      first = false
      return new Promise<Response>(resolve => { release = resolve })
    }
    return response({ sessions: [], activity: [snapshot.activity[1]] })
  })
  vi.stubGlobal('fetch', fetch)
  const mounted = render(view('one'))
  await tick(0)
  const old = sockets[0]!
  const message = old.onmessage!.bind(old)
  hint('runtime.visible_run_started')
  release(response({ sessions: [] }))
  await tick(0)
  expect(send).toHaveBeenLastCalledWith({ runs: 0, autonomous: 1, agents: 0, uncertain: false })
  expect(send).not.toHaveBeenCalledWith({ runs: 0, autonomous: 0, agents: 0, uncertain: false })
  hint('runtime.visible_run_cancelled')
  mounted.rerender(view(null))
  const n = fetch.mock.calls.length
  message(new MessageEvent('message', { data: JSON.stringify({ kind: 'runtime.visible_run_started' }) }))
  await tick(15000)
  expect(fetch.mock.calls).toHaveLength(n)
  expect(send).toHaveBeenLastCalledWith(null)
})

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
  expect(sockets).toHaveLength(0)
})
