/**
 * 410 (stream_pruned) på et TERMINALT run må ikke give «afbrudt».
 *
 * Serveren svarer 410 når runnet er færdigt og loggen ryddet. Rammer
 * genoptagelsen det efter at svaret er persisteret, er turen FÆRDIG —
 * transcriptet bærer svaret. Før rettelsen satte reconcile-grenen
 * `interrupted`, og svaret stod ikke på skærmen før en genindlæsning.
 *
 * Kontrakten: findes svaret i transcriptet → `done`. Et manglende svar og
 * et tomt active-runs-opslag er ikke i sig selv bevis for afbrydelse.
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
const getSessionMock = vi.fn(async () => ({ messages: [] as Array<{ role: string; run_id?: string }> }))
vi.mock('../lib/api', () => ({
  cancelRun: vi.fn().mockResolvedValue(undefined),
  approveTool: vi.fn(),
  denyTool: vi.fn(),
  followRun: (...a: unknown[]) => followRunMock(...a),
  getSession: (...a: unknown[]) => getSessionMock(...(a as [])),
  getActiveRunSessions: () => getActiveRunSessionsMock(),
  hentVentendeGodkendelse: vi.fn(async () => null),
  hentVentendeGodkendelseOveralt: vi.fn(async () => null),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const wrapper = ({ children }: { children: ReactNode }) => (
  <StreamProvider config={cfg}>{children}</StreamProvider>
)
const { StreamProvider } = StreamMod

beforeEach(() => {
  followRunMock.mockClear()
  getActiveRunSessionsMock.mockReset()
  getActiveRunSessionsMock.mockResolvedValue([])
  getSessionMock.mockReset()
  getSessionMock.mockResolvedValue({ messages: [] })
})

async function koerGenoptagelse(mode: 'chat' | 'code') {
  vi.useFakeTimers()
  try {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's', mode }) })
    act(() => { handlersRef.current?.onRunId('run-A') })
    const netErr = Object.assign(new Error('net'), { category: 'network', retryable: true })
    act(() => { handlersRef.current?.onError(netErr as unknown as Error) })
    act(() => { vi.advanceTimersByTime(1000) })
    const onDone = followRunMock.mock.calls.at(-1)![3] as (r: string) => void
    await act(async () => {
      onDone('reconcile')
      await Promise.resolve(); await Promise.resolve(); await Promise.resolve()
      // useRammeReducer samler events op til ét kadence-vindue (rAF eller
      // FALDBAGSKALD_MS) — uden dette skridt står message_stop stadig i køen.
      vi.advanceTimersByTime(150)
    })
    return result
  } finally { vi.useRealTimers() }
}

describe.each(['chat', 'code'] as const)('genoptagelse mod terminalt run — %s', (mode) => {
  it('410 med persisteret svar i transcriptet → done, ikke interrupted', async () => {
    getSessionMock.mockResolvedValue({ messages: [{ role: 'user' }, { role: 'assistant', run_id: 'run-A' }] })
    const result = await koerGenoptagelse(mode)
    expect(result.current.status).toBe('done')
  })

  it('ukendt tilstand uden svar fortsætter genforbindelse', async () => {
    getSessionMock.mockResolvedValue({ messages: [{ role: 'user' }] })
    const result = await koerGenoptagelse(mode)
    expect(result.current.status).toBe('reconnecting')
  })

  it('et ældre svar fra et andet run afslutter ikke det aktuelle run', async () => {
    getSessionMock.mockResolvedValue({ messages: [{ role: 'user' }, { role: 'assistant', run_id: 'old-run' }] })
    const result = await koerGenoptagelse(mode)
    expect(result.current.status).toBe('reconnecting')
  })
})
