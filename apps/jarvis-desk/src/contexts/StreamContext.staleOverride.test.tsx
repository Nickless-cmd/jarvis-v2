/**
 * Composerens send/stop-knap hang i «turen kører» efter turen var færdig (19/12-2026).
 *
 * `streaming` er afledt af `status`, og `status` er `override ?? state.status`.
 * `override` (hung / reconnecting / interrupted / error) blev sat af transport-
 * handlerne, men kun ryddet af ÉN vej (`reconnecting` ved næste frame). Når
 * runnet sluttede uden at override-vejen blev ramt, stod `hung`/`reconnecting`
 * tilbage — og `runLever`/`bgActive` tæller netop dem som «arbejde i gang».
 *
 * Kontrakt: terminal status for SAMME run tilsidesætter en forældet override;
 * et NYERE run røres ikke. Chat og Code deler StreamProvider; de adskiller sig kun
 * ved `opts.mode`, så alle veje køres for begge.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import type { ReactNode } from 'react'
import { renderHook, act } from '@testing-library/react'
import * as StreamMod from './StreamContext'
import { useStream } from '../hooks/useStream'

interface FakeHandlers {
  onEvent: (e: unknown) => void
  onRunId: (id: string) => void
  onHung: () => void
  onInterrupted: () => void
  onReconnecting: () => void
  onError: (e: Error) => void
  onComplete: () => void
}
const handlersRef: { current: FakeHandlers | null } = { current: null }
vi.mock('../lib/streamClient', () => ({
  startStream: (_req: unknown, handlers: FakeHandlers) => {
    handlersRef.current = handlers
    return { abort: vi.fn(), getRunId: () => 'run-A' }
  },
  StreamError: class extends Error { category = 'unknown'; retryable = false },
}))
const followRunMock = vi.fn((..._a: unknown[]) => ({ abort: vi.fn() }))
const getActiveRunSessionsMock = vi.fn(async () => [] as Array<{ session_id: string; run_id: string }>)
vi.mock('../lib/api', () => ({
  apiFetch: vi.fn(async () => ({ state: 'pending' })),
  cancelRun: vi.fn().mockResolvedValue(undefined),
  approveTool: vi.fn(),
  denyTool: vi.fn(),
  followRun: (...a: unknown[]) => followRunMock(...a),
  getSession: vi.fn(async () => ({})),
  getActiveRunSessions: () => getActiveRunSessionsMock(),
  hentVentendeGodkendelse: vi.fn(async () => null),
  hentVentendeGodkendelseOveralt: vi.fn(async () => null),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const wrapper = ({ children }: { children: ReactNode }) => (
  <StreamProvider config={cfg}>{children}</StreamProvider>
)
const { StreamProvider } = StreamMod
const ventRamme = () => act(() => new Promise<void>((r) => setTimeout(r, 120)))
const start = (id = 'run-A') => ({ type: 'message_start', message: { id, model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } } })

beforeEach(() => { followRunMock.mockClear(); getActiveRunSessionsMock.mockReset(); getActiveRunSessionsMock.mockResolvedValue([]) })

describe.each(['chat', 'code'] as const)('stale override — %s', (mode) => {
  const begynd = async () => {
    const hook = renderHook(() => useStream(), { wrapper })
    act(() => { hook.result.current.send('hej', { sessionId: 's', mode }) })
    act(() => { handlersRef.current?.onRunId('run-A'); handlersRef.current?.onEvent(start()) })
    await ventRamme()
    expect(hook.result.current.status).toBe('working')
    return hook
  }

  it('1 normal afslutning: hung → senere message_stop+complete ender i done', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    expect(result.current.status).toBe('hung')
    act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }); handlersRef.current?.onComplete() })
    await ventRamme()
    expect(result.current.status).toBe('done')
  })

  it('2 abort: hung → abort() frigiver composeren', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    await act(async () => { await result.current.abort() })
    act(() => { handlersRef.current?.onComplete() }) // streamClient kalder onComplete ved bruger-abort
    await ventRamme()
    expect(['hung', 'reconnecting', 'working']).not.toContain(result.current.status)
  })

  it('2b abort midt i reconnect: ingen onComplete kommer (forbindelsen er allerede væk)', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onReconnecting() })
    expect(result.current.status).toBe('reconnecting')
    await act(async () => { await result.current.abort() })
    await ventRamme()
    expect(['hung', 'reconnecting', 'working']).not.toContain(result.current.status)
  })

  it('3 reconnect: resume møder 404 (run færdigt server-side) → onComplete → done', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onReconnecting() })
    expect(result.current.status).toBe('reconnecting')
    act(() => { handlersRef.current?.onComplete() }) // streamClient: 404 på resume → onComplete
    await ventRamme()
    expect(result.current.status).toBe('done')
  })

  it('3b reconnect: serveren kører STADIG → forbliver reconnecting (transportbrud ≠ slut)', async () => {
    vi.useFakeTimers()
    try {
      getActiveRunSessionsMock.mockResolvedValue([{ session_id: 's', run_id: 'run-A' }])
      const { result } = renderHook(() => useStream(), { wrapper })
      act(() => { result.current.send('hej', { sessionId: 's', mode }) })
      act(() => { handlersRef.current?.onRunId('run-A') })
      const netErr = Object.assign(new Error('net'), { category: 'network', retryable: true })
      act(() => { handlersRef.current?.onError(netErr as unknown as Error) })
      act(() => { vi.advanceTimersByTime(1000) })
      const onDone = followRunMock.mock.calls.at(-1)![3] as (r: string) => void
      await act(async () => { onDone('reconcile'); await Promise.resolve(); await Promise.resolve() })
      expect(result.current.status).toBe('reconnecting')
    } finally { vi.useRealTimers() }
  })

  it('4 watchdog: hung → events genoptages → working, derefter stop → done', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    act(() => { handlersRef.current?.onEvent({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'x' } }) })
    await ventRamme()
    expect(result.current.status).toBe('working') // livstegn ophæver hung
    act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }); handlersRef.current?.onComplete() })
    await ventRamme()
    expect(result.current.status).toBe('done')
  })

  it('5 manglende message_stop: stream lukker rent (onComplete) mens hung → done', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    act(() => { handlersRef.current?.onComplete() })
    await ventRamme()
    expect(result.current.status).toBe('done')
  })

  it('en recovering-segmentstop er IKKE terminal: working bevares', async () => {
    const { result } = await begynd()
    act(() => {
      handlersRef.current?.onEvent({ type: 'message_delta', delta: { stop_reason: 'recovering' }, usage: { input_tokens: 0, output_tokens: 0 } })
      handlersRef.current?.onEvent({ type: 'message_stop' })
      handlersRef.current?.onComplete()
    })
    await act(() => new Promise<void>((r) => setTimeout(r, 1100)))
    expect(result.current.status).toBe('working')
    expect(result.current.turSlut).toBeNull()
  })

  it('abort() af run A rører ikke et NYERE run der startes mens cancel er undervejs', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    let afbrudt: Promise<void> = Promise.resolve()
    act(() => { afbrudt = result.current.abort() })
    act(() => { result.current.send('næste', { sessionId: 's', mode }) })
    act(() => { handlersRef.current?.onRunId('run-B'); handlersRef.current?.onEvent(start('run-B')) })
    await act(async () => { await afbrudt })
    await ventRamme()
    expect(result.current.status).toBe('working')
  })

  it('en ny tur arver ikke den gamle turs hung', async () => {
    const { result } = await begynd()
    act(() => { handlersRef.current?.onHung() })
    act(() => { result.current.send('næste', { sessionId: 's', mode }) })
    expect(result.current.status).not.toBe('hung')
  })
})

describe('overrideEfterTerminal — run-identitet er eksplicit', () => {
  const f = (StreamMod as unknown as Record<string, unknown>).overrideEfterTerminal as
    ((o: { kind: string; runId: string | null } | null, terminalRunId: string | null) => unknown) | undefined
  it('terminal for SAMME run rydder', () => {
    expect(f?.({ kind: 'hung', runId: 'A' }, 'A')).toBeNull()
  })
  it('terminal for et ÆLDRE run rører IKKE et nyere runs override', () => {
    const o = { kind: 'hung', runId: 'B' }
    expect(f?.(o, 'A')).toBe(o)
  })
  it('ukendt id på den ene side (samme fenced tur) rydder', () => {
    expect(f?.({ kind: 'reconnecting', runId: null }, 'A')).toBeNull()
    expect(f?.({ kind: 'reconnecting', runId: 'A' }, null)).toBeNull()
  })
})
