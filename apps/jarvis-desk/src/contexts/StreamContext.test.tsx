import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import type { ReactNode } from 'react'
import { renderHook, act } from '@testing-library/react'
import { StreamProvider } from './StreamContext'
import { useStream } from '../hooks/useStream'
import { onUnauthorized } from '../lib/authEvents'

interface FakeHandlers {
  onEvent: (e: unknown) => void
  onRunId: (id: string) => void
  onHung: () => void
  onInterrupted: () => void
  onError: (e: Error) => void
  onComplete: () => void
}
const handlersRef: { current: FakeHandlers | null } = { current: null }

// Standard-implementeringen kan overtages pr. test, saa en test kan samle ALLE
// generationer i stedet for kun den seneste.
const startStreamImpl: { current: ((r: unknown, h: FakeHandlers) => unknown) | null } = {
  current: null,
}
vi.mock('../lib/streamClient', () => ({
  startStream: (_req: unknown, handlers: FakeHandlers) => {
    if (startStreamImpl.current) return startStreamImpl.current(_req, handlers)
    handlersRef.current = handlers
    return { abort: vi.fn(), getRunId: () => 'visible-1' }
  },
  StreamError: class extends Error { category = 'unknown'; retryable = false },
}))
const cancelRunMock = vi.fn().mockResolvedValue(undefined)
const followRunMock = vi.fn((..._a: unknown[]) => ({ abort: vi.fn() }))
vi.mock('../lib/api', () => ({
  cancelRun: (...a: unknown[]) => cancelRunMock(...a),
  approveTool: vi.fn(),
  denyTool: vi.fn(),
  followRun: (...a: unknown[]) => followRunMock(...a),
  // Opsamlingen af et ventende godkendelses-kort (20/9-2026). Den kaldes kun
  // mens en tur arbejder OG der ikke allerede er et kort.
  hentVentendeGodkendelse: vi.fn(async () => null),
  hentVentendeGodkendelseOveralt: vi.fn(async () => null),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const wrapper = ({ children }: { children: ReactNode }) => (
  <StreamProvider config={cfg}>{children}</StreamProvider>
)

describe('StreamContext', () => {
  // Stream-events anvendes én gang pr. frame (lib/useRammeReducer) — vent på den.
  const ventRamme = () => act(() => new Promise<void>((r) => setTimeout(r, 120)))

  it('send → working, message_stop → done', async () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => {
      handlersRef.current?.onRunId('visible-1')
      handlersRef.current?.onEvent({ type: 'message_start', message: { id: 'visible-1', model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } } })
    })
    await ventRamme()
    expect(result.current.status).toBe('working')
    act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }) })
    await ventRamme()
    expect(result.current.status).toBe('done')
  })

  it('follows a recovering segment instead of completing the agentic run', async () => {
    followRunMock.mockClear()
    const { result, unmount } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 'recover-session' }) })
    act(() => {
      handlersRef.current?.onEvent({ type: 'message_delta', delta: { stop_reason: 'recovering' },
        usage: { input_tokens: 0, output_tokens: 0 } })
      handlersRef.current?.onEvent({ type: 'message_stop' })
      handlersRef.current?.onComplete()
    })
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 1100)))
    expect(result.current.status).toBe('reconnecting')
    expect(followRunMock).toHaveBeenCalled()
    const onEvent = followRunMock.mock.calls.at(-1)![2] as (event: unknown) => void
    const onComplete = followRunMock.mock.calls.at(-1)![3] as (reason: string) => void
    const calls = followRunMock.mock.calls.length
    act(() => {
      onEvent({ type: 'message_delta', delta: { stop_reason: 'recovering' },
        usage: { input_tokens: 0, output_tokens: 0 } })
      onEvent({ type: 'message_stop' })
      onComplete('terminal')
    })
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 1100)))
    expect(followRunMock.mock.calls.length).toBeGreaterThan(calls)
    expect(result.current.status).toBe('reconnecting')
    unmount()
  })

  it('knytter et live approval-kort til den afsendende session', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 'session-a' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'approval-a', tool: 'bash', message: 'ls' },
      })
    })
    expect(result.current.pendingApproval).toMatchObject({
      approvalId: 'approval-a', sessionId: 'session-a',
    })
  })

  it('onHung → hung status', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => { handlersRef.current?.onHung() })
    expect(result.current.status).toBe('hung')
  })

  it('abort() calls cancelRun with active run_id then aborts', async () => {
    cancelRunMock.mockClear()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => { handlersRef.current?.onRunId('visible-1') })
    await act(async () => { await result.current.abort() })
    expect(cancelRunMock).toHaveBeenCalledWith(cfg, 'visible-1')
  })

  it('app_action_request → pendingAppAction; survives message_stop; armable auto-continue', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('ret bug i db.py', { sessionId: 's' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event',
        kind: 'app_action_request',
        payload: { action: 'switch_to_code_mode', reason: 'kræver filer', original_message: 'ret bug i db.py' },
      })
    })
    expect(result.current.pendingAppAction).toEqual({
      action: 'switch_to_code_mode',
      reason: 'kræver filer',
      originalMessage: 'ret bug i db.py',
    })
    // Kortet skal OVERLEVE message_stop (Jarvis afslutter turen; kortet bliver stående).
    act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }) })
    expect(result.current.pendingAppAction).not.toBeNull()

    // Auto-continue arm/consume.
    act(() => { result.current.armAutoContinue('ret bug i db.py') })
    expect(result.current.autoContinue).toBe('ret bug i db.py')
    let consumed: string | null = null
    act(() => { consumed = result.current.consumeAutoContinue() })
    expect(consumed).toBe('ret bug i db.py')
    expect(result.current.autoContinue).toBeNull()

    // clearAppAction rydder kortet.
    act(() => { result.current.clearAppAction() })
    expect(result.current.pendingAppAction).toBeNull()
  })

  it('error-system_event → status=error + struktureret streamError; clearError rydder', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'error',
        payload: { type: 'error', code: 'provider_rate_limited', severity: 'warning',
                   message: 'Rate-limited', fix_hint: 'Vent lidt', retryable: true,
                   correlation_id: 'visible-1' },
      })
    })
    expect(result.current.status).toBe('error')
    expect(result.current.streamError?.code).toBe('provider_rate_limited')
    expect(result.current.streamError?.severity).toBe('warning')
    expect(result.current.streamError?.retryable).toBe(true)
    // FIX: clearError virker (var no-op før).
    act(() => { result.current.clearError() })
    expect(result.current.streamError).toBeNull()
    expect(result.current.status).not.toBe('error')
  })

  it('netværksfejl → auto-reconnect (status=reconnecting + followRun kaldt), ikke terminal error', () => {
    followRunMock.mockClear()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    const netErr = Object.assign(new Error('net'), { category: 'network', retryable: true })
    act(() => { handlersRef.current?.onError(netErr as unknown as Error) })
    expect(result.current.status).toBe('reconnecting')
    expect(result.current.streamError).toBeNull() // ikke en terminal fejl
  })

  it('onInterrupted starter sikker reattach foer det manuelle kort vises', () => {
    vi.useFakeTimers()
    try {
      followRunMock.mockClear()
      const { result } = renderHook(() => useStream(), { wrapper })
      act(() => { result.current.send('hej', { sessionId: 's' }) })

      act(() => { handlersRef.current?.onInterrupted() })

      expect(result.current.status).toBe('reconnecting')
      expect(result.current.status).not.toBe('interrupted')
      act(() => { vi.advanceTimersByTime(1000) })
      expect(followRunMock).toHaveBeenCalledTimes(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it('et gammelt Genoptag-klik er harmlost efter forbindelsen er sund igen', () => {
    vi.useFakeTimers()
    try {
      followRunMock.mockClear()
      const { result } = renderHook(() => useStream(), { wrapper })
      act(() => { result.current.send('hej', { sessionId: 's' }) })
      act(() => { handlersRef.current?.onInterrupted() })
      const gammeltGenoptag = result.current.continueFromPartial
      act(() => { vi.advanceTimersByTime(1000) })
      const onEvent = followRunMock.mock.calls[0]?.[2] as ((event: unknown) => void) | undefined
      act(() => { onEvent?.({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'tilbage' } }) })
      expect(result.current.status).toBe('working')

      act(() => { gammeltGenoptag() })

      expect(result.current.status).toBe('working')
      expect(followRunMock).toHaveBeenCalledTimes(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it('ikke-retryable fejl → terminal error med struktureret besked', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    const authErr = Object.assign(new Error('401'), { category: 'auth', retryable: false })
    act(() => { handlersRef.current?.onError(authErr as unknown as Error) })
    expect(result.current.status).toBe('error')
    expect(result.current.streamError?.code).toBe('auth')
  })

  it('serverens afvisning (5xx med forklaring) viser dens ord — ikke «Forbindelsen blev afbrudt»', () => {
    // 8/10-2026: en 503 fra medlemschat-spærringen endte som en løgn om
    // forbindelsen. Kategorien `refused` bærer serverens egen besked igennem.
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    const refused = Object.assign(new Error('Medlemschat er sat på pause.'), {
      category: 'refused', retryable: false, statusCode: 503,
    })
    act(() => { handlersRef.current?.onError(refused as unknown as Error) })
    expect(result.current.status).toBe('error')
    expect(result.current.streamError?.message).toBe('Medlemschat er sat på pause.')
    expect(result.current.streamError?.retryable).toBe(false)
  })

  it('a v2 stream 401 invalidates browser login without marking the run done', () => {
    let unauthorized = 0
    const stop = onUnauthorized(() => { unauthorized += 1 })
    try {
      const { result } = renderHook(() => useStream(), { wrapper })
      act(() => { result.current.send('hej', { sessionId: 's' }) })
      const authErr = Object.assign(new Error('401'), { category: 'auth', retryable: false, statusCode: 401 })
      act(() => { handlersRef.current?.onError(authErr as unknown as Error) })
      expect(unauthorized).toBe(1)
      expect(result.current.status).toBe('error')
    } finally { stop() }
  })
})

// ─────────────────────────────────────────────────────────────────────────
// Fase 10, kriterium 3: «fences late old-generation callbacks»
//
// Maalt 13/9-2026: baade `controlRef.current = startStream(...)` og
// `reconnectCtrlRef.current = followRun(...)` blev overskrevet UDEN at den
// forrige blev afbrudt. To stroemme dispatchede ind i samme reducer.
// ─────────────────────────────────────────────────────────────────────────

describe('generations-hegn i StreamContext', () => {
  /** Saml ALLE handler-saet, ikke kun det seneste. */
  function alleGenerationer() {
    const gen: { handlers: FakeHandlers; abort: ReturnType<typeof vi.fn> }[] = []
    startStreamImpl.current = (_req: unknown, handlers: FakeHandlers) => {
      const abort = vi.fn()
      gen.push({ handlers, abort })
      return { abort, getRunId: () => `visible-${gen.length}` }
    }
    return gen
  }

  // Uden den her laekker overtagelsen til de FOELGENDE describe-blokke, og
  // `handlersRef` bliver aldrig fyldt dér. Min egen reattach-test maalte
  // ingenting paa grund af det.
  afterEach(() => { startStreamImpl.current = null })

  function bashKort(session: string, id: string) {
    return { type: 'system_event', kind: 'approval_request', payload: {
      approval_id: id, session_id: session, tool: 'bash', detail: 'printf 871',
    } }
  }

  it('stop rydder kun eget Bash-kort og ignorerer sene rammer fra samme tur', async () => {
    const gen = alleGenerationer()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('en', { sessionId: 's' }) })
    act(() => { gen[0]!.handlers.onEvent(bashKort('s', 'første')) })
    act(() => { result.current.send('to', { sessionId: 't' }) })
    act(() => { gen[1]!.handlers.onEvent(bashKort('t', 'andet')) })
    expect(result.current.pendingApprovals.t?.approvalId).toBe('andet')
    await act(async () => { await result.current.abort() })
    expect(gen[1]!.abort).toHaveBeenCalledOnce()
    expect(Object.keys(result.current.pendingApprovals)).toEqual(['s'])
    act(() => { gen[1]!.handlers.onEvent(bashKort('t', 'andet')) })
    expect(Object.keys(result.current.pendingApprovals)).toEqual(['s'])
    expect(result.current.pendingApprovals.s?.approvalId).toBe('første')
  })

  it('et forsinket stop bevarer det nye run og dets Bash-kort i samme session', async () => {
    const gen = alleGenerationer()
    const { result } = renderHook(() => useStream(), { wrapper })
    let afslut!: () => void
    cancelRunMock.mockImplementationOnce(() => new Promise<void>(resolve => { afslut = resolve }))
    act(() => { result.current.send('en', { sessionId: 's' }) })
    let stop!: Promise<void>
    act(() => { stop = result.current.abort() })
    act(() => { result.current.send('to', { sessionId: 's' }) })
    act(() => { gen[1]!.handlers.onEvent(bashKort('s', 'nyt')) })
    await act(async () => { afslut(); await stop })
    expect(gen[1]!.abort).not.toHaveBeenCalled()
    expect(result.current.pendingApprovals.s?.approvalId).toBe('nyt')
  })

  it('et nyt send AFBRYDER den forrige stroem', () => {
    const gen = alleGenerationer()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('en', { sessionId: 's' }) })
    act(() => { result.current.send('to', { sessionId: 's' }) })
    expect(gen.length).toBe(2)
    expect(gen[0]!.abort).toHaveBeenCalled()
  })

  it('en AFLOEST stroem skriver ikke i tilstanden', () => {
    const gen = alleGenerationer()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('en', { sessionId: 's' }) })
    act(() => { result.current.send('to', { sessionId: 's' }) })

    // Den GAMLE generation leverer en sen fejl-ramme.
    act(() => {
      gen[0]!.handlers.onEvent({
        type: 'system_event', kind: 'error',
        payload: { message: 'spoegelse fra en doed stroem' },
      })
    })
    expect(JSON.stringify(result.current.streamError ?? {}))
      .not.toContain('spoegelse')
  })

  it('den AKTUELLE stroem skriver stadig — hegnet maa ikke slukke den', () => {
    const gen = alleGenerationer()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('en', { sessionId: 's' }) })
    act(() => { result.current.send('to', { sessionId: 's' }) })
    act(() => {
      gen[1]!.handlers.onEvent({
        type: 'system_event', kind: 'error',
        payload: { message: 'aegte fejl' },
      })
    })
    expect(JSON.stringify(result.current.streamError ?? {})).toContain('aegte fejl')
  })
})

describe('generations-hegn paa reattach', () => {
  /** Saml alle `followRun`-kald med hver sin handler og abort-spion. */
  function alleFollows() {
    const gen: { paaEvent: (e: unknown) => void; abort: ReturnType<typeof vi.fn> }[] = []
    followRunMock.mockImplementation(
      (..._a: unknown[]) => {
        const abort = vi.fn()
        gen.push({ paaEvent: _a[2] as (e: unknown) => void, abort })
        return { abort }
      },
    )
    return gen
  }

  // `reattach` planlaegger sit arbejde med `setTimeout(arm, delay)`. Uden
  // falske timere sker der INTET, og testen maaler ingenting — hvilket var
  // praecis hvad foerste udgave gjorde.
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers(); followRunMock.mockReset() })

  /** Fremkald en netvaerksfejl, som er det der udloeser `reattach`. */
  function brudPaaNettet() {
    const fejl = Object.assign(new Error('brud'), {
      category: 'network', retryable: true,
    })
    act(() => { (handlersRef.current as unknown as {
      onError: (e: Error) => void }).onError(fejl as Error) })
    act(() => { vi.advanceTimersByTime(10_000) })
  }

  it('genforbinder til eget run-id, selv hvis sessionen faar et nyt run', () => {
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => { handlersRef.current?.onRunId('visible-1') })
    brudPaaNettet()
    expect(followRunMock).toHaveBeenLastCalledWith(
      expect.anything(), 's', expect.any(Function), expect.any(Function), 'visible-1')
  })

  it('stop under genforbindelse afviser en sen fejl fra den stoppede tur', async () => {
    const gen = alleFollows()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    brudPaaNettet()
    await act(async () => { await result.current.abort() })
    expect(gen[0]!.abort).toHaveBeenCalledOnce()
    act(() => {
      gen[0]!.paaEvent({ type: 'system_event', kind: 'error', payload: { message: 'sen fejl' } })
    })
    expect(result.current.streamError).toBeNull()
  })

  it('et nyt reattach AFBRYDER det forrige', () => {
    const gen = alleFollows()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    brudPaaNettet()
    brudPaaNettet()
    expect(gen.length).toBeGreaterThanOrEqual(2)
    expect(gen[0]!.abort).toHaveBeenCalled()
  })

  it('et AFLOEST reattach skriver ikke i tilstanden', () => {
    const gen = alleFollows()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    brudPaaNettet()
    brudPaaNettet()

    act(() => {
      gen[0]!.paaEvent({
        type: 'system_event', kind: 'error',
        payload: { message: 'spoegelse fra et doedt reattach' },
      })
    })
    expect(JSON.stringify(result.current.streamError ?? {}))
      .not.toContain('spoegelse')
  })

  it('det AKTUELLE reattach skriver stadig', () => {
    const gen = alleFollows()
    const { result } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    brudPaaNettet()
    brudPaaNettet()

    act(() => {
      gen[gen.length - 1]!.paaEvent({
        type: 'system_event', kind: 'error',
        payload: { message: 'aegte reattach-fejl' },
      })
    })
    expect(JSON.stringify(result.current.streamError ?? {}))
      .toContain('aegte reattach-fejl')
  })
})

/**
 * Opsamling af et kort vi aldrig så (Bjørn 20/9-2026): «jeg sidder og laver
 * noget med ham i desk og så står han bare og hænger, indtil jeg kigger på min
 * telefon og så ligger der et approval card».
 *
 * Kortet kommer som et live-event. Er streamen ikke forbundet netop da, ser
 * desk det aldrig — og Jarvis ser ud til at stalle. Derfor spørger vi selv,
 * men kun i præcis det vindue hvor han venter.
 */
describe('StreamContext · opsamling af ventende godkendelse', () => {
  it('bevarer sessions-id fra en godkendelse hentet paa tvaers af sessioner', async () => {
    const { hentVentendeGodkendelseOveralt } = await import('../lib/api')
    vi.mocked(hentVentendeGodkendelseOveralt).mockResolvedValueOnce({
      approvalId: 'approval-b', tool: 'bash', action: 'pwd', sessionId: 'session-b', expiresAt: '',
    })
    const { result } = renderHook(() => useStream(), { wrapper })
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(result.current.pendingApproval).toMatchObject({
      approvalId: 'approval-b', sessionId: 'session-b',
    })
  })
  it('spørger IKKE når der ikke kører en tur', async () => {
    const { hentVentendeGodkendelse } = await import('../lib/api')
    ;(hentVentendeGodkendelse as unknown as { mockClear: () => void }).mockClear()
    renderHook(() => useStream(), { wrapper })
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    expect(hentVentendeGodkendelse).not.toHaveBeenCalled()
  })
})

/**
 * Pr.-session pendingApproval-slot (22/12-2026).
 *
 * Før boede `pendingApproval` i ÉT globalt useState-slot: et kort fra session B
 * erstattede kortet fra session A, og send()/message_stop i B ryddede A's kort.
 * Hver samtale skal beholde sit eget kort, mens agent-kort fortsat vises overalt.
 */
describe('StreamContext · pendingApproval pr. session (22/12-2026)', () => {
  it('bevarer kortet i session A naar session B faar sit eget, og skift mellem dem viser hvert sit kort', async () => {
    const { SessionContext } = await import('./SessionContext')
    let activeId: string | null = 'session-a'
    const wrap = ({ children }: { children: ReactNode }) => (
      <SessionContext.Provider value={{ activeId } as unknown as import('./SessionContext').SessionContextValue}>
        <StreamProvider config={cfg}>{children}</StreamProvider>
      </SessionContext.Provider>
    )
    const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })

    // Session A sender og får sit kort.
    act(() => { result.current.send('kør i A', { sessionId: 'session-a' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-a', tool: 'bash', message: 'ls A', session_id: 'session-a' },
      })
    })
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })

    // Skift til session B, send og få B's eget kort.
    activeId = 'session-b'
    rerender()
    expect(result.current.pendingApproval).toBeNull()

    act(() => { result.current.send('kør i B', { sessionId: 'session-b' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-b', tool: 'write_file', message: 'skriv B', session_id: 'session-b' },
      })
    })
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-b', sessionId: 'session-b' })
    expect(result.current.pendingApprovals['session-a']).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })
    expect(result.current.pendingApprovals['session-b']).toMatchObject({ approvalId: 'ap-b', sessionId: 'session-b' })

    // Skift tilbage til A — A's kort er IKKE forsvundet.
    activeId = 'session-a'
    rerender()
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })

    // Skift tilbage til B — B's kort er der også stadig.
    activeId = 'session-b'
    rerender()
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-b', sessionId: 'session-b' })
    unmount()
  })

  it('send og message_stop i session B rydder kun B — aldrig A\'s kort', async () => {
    const { SessionContext } = await import('./SessionContext')
    let activeId: string | null = 'session-a'
    const wrap = ({ children }: { children: ReactNode }) => (
      <SessionContext.Provider value={{ activeId } as unknown as import('./SessionContext').SessionContextValue}>
        <StreamProvider config={cfg}>{children}</StreamProvider>
      </SessionContext.Provider>
    )
    const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })

    // Session A får sit kort.
    act(() => { result.current.send('kør i A', { sessionId: 'session-a' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-a', tool: 'bash', message: 'ls A', session_id: 'session-a' },
      })
    })

    // Session B sender (må ikke rydde A), får kort B, og slutter med message_stop (rydder kun B).
    activeId = 'session-b'
    rerender()
    act(() => { result.current.send('første i B', { sessionId: 'session-b' }) })
    expect(result.current.pendingApprovals['session-a']).toMatchObject({ approvalId: 'ap-a' })

    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-b', tool: 'bash', message: 'ls B', session_id: 'session-b' },
      })
    })
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-b', sessionId: 'session-b' })

    act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }) })
    expect(result.current.pendingApproval).toBeNull()
    expect(result.current.pendingApprovals['session-b']).toBeUndefined()
    expect(result.current.pendingApprovals['session-a']).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })

    // Et nyt send i B må heller ikke rydde A's kort.
    act(() => { result.current.send('næste i B', { sessionId: 'session-b' }) })
    expect(result.current.pendingApprovals['session-a']).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })

    // Skift tilbage til A — A's kort står urørt.
    activeId = 'session-a'
    rerender()
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })
    unmount()
  })

  it('poll der finder et kort i session B erstatter ikke A\'s eksisterende kort', async () => {
    const { SessionContext } = await import('./SessionContext')
    const { hentVentendeGodkendelseOveralt } = await import('../lib/api')
    const { vaagn } = await import('../lib/ro')
    vaagn()
    vi.mocked(hentVentendeGodkendelseOveralt).mockResolvedValueOnce({
      approvalId: 'ap-b-poll', tool: 'bash', action: 'pwd', sessionId: 'session-b', expiresAt: '',
    })

    let activeId: string | null = 'session-a'
    const wrap = ({ children }: { children: ReactNode }) => (
      <SessionContext.Provider value={{ activeId } as unknown as import('./SessionContext').SessionContextValue}>
        <StreamProvider config={cfg}>{children}</StreamProvider>
      </SessionContext.Provider>
    )
    const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })

    // Session A har allerede sit kort før poll-svaret for B lander.
    act(() => { result.current.send('kør i A', { sessionId: 'session-a' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-a', tool: 'bash', message: 'ls A', session_id: 'session-a' },
      })
    })
    await act(async () => { await new Promise((r) => setTimeout(r, 50)) })

    // Begge kort findes side om side; aktiv session A ser stadig A's kort.
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })
    expect(result.current.pendingApprovals['session-b']).toMatchObject({ approvalId: 'ap-b-poll', sessionId: 'session-b' })

    // Skifter brugeren til B, vises B's kort.
    activeId = 'session-b'
    rerender()
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-b-poll', sessionId: 'session-b' })
    unmount()
  })

  it('approve paa B\'s kort rydder kun B og lader A\'s kort staa', async () => {
    const { SessionContext } = await import('./SessionContext')
    const { approveTool } = await import('../lib/api')
    vi.mocked(approveTool).mockResolvedValue(undefined as never)
    let activeId: string | null = 'session-a'
    const wrap = ({ children }: { children: ReactNode }) => (
      <SessionContext.Provider value={{ activeId } as unknown as import('./SessionContext').SessionContextValue}>
        <StreamProvider config={cfg}>{children}</StreamProvider>
      </SessionContext.Provider>
    )
    const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })

    act(() => { result.current.send('A', { sessionId: 'session-a' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-a', tool: 'bash', message: 'ls A', session_id: 'session-a' },
      })
    })
    activeId = 'session-b'
    rerender()
    act(() => { result.current.send('B', { sessionId: 'session-b' }) })
    act(() => {
      handlersRef.current?.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'ap-b', tool: 'bash', message: 'ls B', session_id: 'session-b' },
      })
    })

    act(() => { result.current.approve('ap-b') })
    expect(result.current.pendingApprovals['session-b']).toBeUndefined()
    expect(result.current.pendingApprovals['session-a']).toMatchObject({ approvalId: 'ap-a' })

    activeId = 'session-a'
    rerender()
    expect(result.current.pendingApproval).toMatchObject({ approvalId: 'ap-a', sessionId: 'session-a' })
    unmount()
  })

  it('bevarer agent-kort overalt paa tvaers af samtaler og overlever send/message_stop', async () => {
    const { SessionContext } = await import('./SessionContext')
    const agentApi = await import('../lib/agentContractApi')
    const { vaagn } = await import('../lib/ro')
    vaagn()
    const spy = vi.spyOn(agentApi, 'hentVentendeAgentGodkendelse').mockResolvedValue({
      approvalId: 'agent-1', tool: 'exec_command', action: 'pytest', sessionId: 'session-a', digest: 'd1',
    })
    try {
      let activeId: string | null = 'session-b'
      const wrap = ({ children }: { children: ReactNode }) => (
        <SessionContext.Provider value={{ activeId } as unknown as import('./SessionContext').SessionContextValue}>
          <StreamProvider config={cfg}>{children}</StreamProvider>
        </SessionContext.Provider>
      )
      const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })
      await act(async () => { await new Promise((r) => setTimeout(r, 50)) })

      // Agent-kortet fra session-a er synligt i session-b (vises overalt med vilje).
      expect(result.current.pendingApproval).toMatchObject({
        approvalId: 'agent-1', kind: 'agent', sessionId: 'session-a',
      })

      // send + message_stop i session-b må ikke rydde agent-kortet.
      act(() => { result.current.send('hej i B', { sessionId: 'session-b' }) })
      act(() => { handlersRef.current?.onEvent({ type: 'message_stop' }) })
      expect(result.current.pendingApproval).toMatchObject({
        approvalId: 'agent-1', kind: 'agent', sessionId: 'session-a',
      })

      // Også synligt uden aktiv session.
      activeId = null
      rerender()
      expect(result.current.pendingApproval).toMatchObject({
        approvalId: 'agent-1', kind: 'agent', sessionId: 'session-a',
      })
      unmount()
    } finally {
      spy.mockRestore()
    }
  })
})

it('refreshes matching active history once for the current pause signal', async () => {
  const { SessionContext } = await import('./SessionContext')
  const refreshMessages = vi.fn().mockResolvedValue(undefined)
  const session = { activeId: 's', refreshMessages } as unknown as import('./SessionContext').SessionContextValue
  const wrap = ({ children }: { children: ReactNode }) => (
    <SessionContext.Provider value={session}><StreamProvider config={cfg}>{children}</StreamProvider></SessionContext.Provider>
  )
  const { result, unmount } = renderHook(() => useStream(), { wrapper: wrap })
  act(() => result.current.send('hej', { sessionId: 's' }))
  act(() => {
    handlersRef.current!.onRunId('visible-1')
    handlersRef.current!.onEvent({ type: 'system_event', kind: 'routine_pause_available', payload: { run_id: 'other' } })
  })
  expect(refreshMessages).not.toHaveBeenCalled()
  act(() => {
    handlersRef.current!.onEvent({ type: 'system_event', kind: 'routine_pause_available', payload: { run_id: 'visible-1' } })
    handlersRef.current!.onEvent({ type: 'system_event', kind: 'routine_pause_available', payload: { run_id: 'visible-1' } })
  })
  expect(refreshMessages).toHaveBeenCalledTimes(1)
  unmount()
})

it('does not refresh old pause history after session or credential switch', async () => {
  const { SessionContext } = await import('./SessionContext')
  const refreshMessages = vi.fn().mockResolvedValue(undefined)
  let activeId = 's'
  let token = 't'
  const wrap = ({ children }: { children: ReactNode }) => (
    <SessionContext.Provider value={{ activeId, refreshMessages } as unknown as import('./SessionContext').SessionContextValue}>
      <StreamProvider config={{ apiBaseUrl: 'http://t', authToken: token }}>{children}</StreamProvider>
    </SessionContext.Provider>
  )
  const { result, rerender, unmount } = renderHook(() => useStream(), { wrapper: wrap })
  act(() => { result.current.send('hej', { sessionId: 's' }); handlersRef.current!.onRunId('visible-1') })
  const old = handlersRef.current!
  activeId = 'other'
  rerender()
  act(() => old.onEvent({ type: 'system_event', kind: 'routine_pause_available', payload: { run_id: 'visible-1' } }))
  activeId = 's'
  token = 'different-account'
  rerender()
  act(() => old.onEvent({ type: 'system_event', kind: 'routine_pause_available', payload: { run_id: 'visible-1' } }))
  expect(refreshMessages).not.toHaveBeenCalled()
  unmount()
})


it('sends a selected surface only once and only to its session', () => {
  const requests: unknown[] = []
  startStreamImpl.current = (request) => { requests.push(request); return { abort: vi.fn() } }
  try {
    const { result } = renderHook(() => useStream(), { wrapper })
    const surface = { run_id: 'r', surface_id: 'surface', revision: 1 }
    act(() => result.current.selectSurface('s', surface))
    act(() => result.current.send('which surface?', { sessionId: 's' }))
    expect(requests[0]).toMatchObject({ selectedSurface: surface })
    act(() => result.current.send('next', { sessionId: 's' }))
    expect(requests[1]).toMatchObject({ selectedSurface: undefined })
    act(() => result.current.selectSurface('s', surface))
    act(() => result.current.send('foreign', { sessionId: 'other' }))
    expect(requests[2]).toMatchObject({ selectedSurface: undefined })
  } finally { startStreamImpl.current = null }
})
