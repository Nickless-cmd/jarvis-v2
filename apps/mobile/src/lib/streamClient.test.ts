const mockAddEventListener = jest.fn()
const mockClose = jest.fn()

jest.mock('react-native-sse', () => {
  return jest.fn().mockImplementation(() => ({
    addEventListener: mockAddEventListener,
    close: mockClose
  }))
})

import EventSource from 'react-native-sse'
import { followSession, startStream } from './streamClient'
import type { StreamEvent } from './sseProtocol'
import type { ApiConfig } from './types'

const config: ApiConfig = {
  apiBaseUrl: 'https://api.srvlab.dk/',
  authToken: 'token'
}

type Listener = (event: { data?: string | null; message?: string }) => void

const getListener = (name: string): Listener => {
  const call = mockAddEventListener.mock.calls.find(([eventName]) => eventName === name)
  if (!call) {
    throw new Error(`Missing listener for ${name}`)
  }
  return call[1] as Listener
}

beforeEach(() => {
  jest.useFakeTimers()
  jest.clearAllMocks()
})

afterEach(() => jest.useRealTimers())

it('passiv mobil følger det konkrete run fra snapshot uden at starte et nyt', () => {
  followSession(config, 's1', { onEvent: jest.fn() }, 'run-2')
  expect(EventSource).toHaveBeenCalledWith(
    'https://api.srvlab.dk/chat/runs/run-2/subscribe?from_idx=0',
    expect.objectContaining({ method: 'GET' })
  )
})

it('passiv follow af kendt run genoptager fra offset efter et stille brud', () => {
  const onReconnecting = jest.fn()
  const control = followSession(config, 's1', { onEvent: jest.fn(), onReconnecting }, 'visible-follow')
  getListener('content_block_delta')({ data: JSON.stringify({
    type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Hej' }
  }) })
  jest.advanceTimersByTime(25_000)
  expect(onReconnecting).toHaveBeenCalledWith(1)
  jest.advanceTimersByTime(500)
  expect(EventSource).toHaveBeenLastCalledWith(
    'https://api.srvlab.dk/chat/runs/visible-follow/subscribe?from_idx=1',
    expect.objectContaining({ method: 'GET' })
  )
  control.abort()
})

it('forwards parsed events and completes on message_stop', () => {
  const onEvent = jest.fn<void, [StreamEvent]>()
  const onComplete = jest.fn()
  const control = startStream(
    {
      config,
      sessionId: 's1',
      message: 'Hej'
    },
    { onEvent, onComplete }
  )

  getListener('message_start')({
    data: JSON.stringify({
      type: 'message_start',
      message: {
        id: 'm1',
        model: 'deepseek',
        provider: 'ollama',
        lane: 'primary',
        session_id: 's1',
        usage: { input_tokens: 0, output_tokens: 0 }
      }
    })
  })
  getListener('message_stop')({
    data: JSON.stringify({ type: 'message_stop' })
  })

  expect(onEvent).toHaveBeenCalledTimes(2)
  expect(onComplete).toHaveBeenCalledTimes(1)
  expect(mockClose).toHaveBeenCalledTimes(1)
  expect(control.getRunId()).toBe('m1')
})

it('captures run id from system_event run payload', () => {
  const onRunId = jest.fn()
  const control = startStream(
    {
      config,
      sessionId: 's1',
      message: 'Hej'
    },
    { onEvent: jest.fn(), onRunId }
  )

  getListener('system_event')({
    data: JSON.stringify({
      type: 'system_event',
      kind: 'run',
      payload: { run_id: 'visible-2' }
    })
  })

  expect(onRunId).toHaveBeenCalledWith('visible-2')
  expect(control.getRunId()).toBe('visible-2')
})

it('reports interruption through error handler', () => {
  const onInterrupted = jest.fn()
  const onError = jest.fn()
  startStream(
    {
      config,
      sessionId: 's1',
      message: 'Hej'
    },
    { onEvent: jest.fn(), onInterrupted, onError }
  )

  getListener('error')({ message: 'Stream interrupted' })

  expect(onInterrupted).toHaveBeenCalledTimes(1)
  expect(onError).toHaveBeenCalledWith(expect.any(Error))
  expect(mockClose).toHaveBeenCalledTimes(1)
})

it('closes and reports malformed json payloads', () => {
  const onEvent = jest.fn<void, [StreamEvent]>()
  const onInterrupted = jest.fn()
  const onError = jest.fn()
  startStream(
    {
      config,
      sessionId: 's1',
      message: 'Hej'
    },
    { onEvent, onInterrupted, onError }
  )

  expect(() => {
    getListener('message_start')({ data: '{not-json' })
  }).not.toThrow()

  expect(onEvent).not.toHaveBeenCalled()
  expect(onInterrupted).toHaveBeenCalledTimes(1)
  expect(onError).toHaveBeenCalledWith(expect.any(Error))
  expect(mockClose).toHaveBeenCalledTimes(1)
})

it('sends the expected request payload and auth header', () => {
  startStream(
    {
      config,
      sessionId: 's1',
      message: 'Hej',
      approvalMode: 'trust',
      thinkingMode: 'fast',
      mode: 'code',
      model: 'deepseek-r1',
      providerChoice: 'ollama',
      researchMode: true
    },
    { onEvent: jest.fn() }
  )

  expect(EventSource).toHaveBeenCalledWith(
    'https://api.srvlab.dk/chat/stream/v2',
    expect.objectContaining({
      method: 'POST',
      pollingInterval: 0,
      headers: expect.objectContaining({
        Accept: 'text/event-stream',
        'Content-Type': 'application/json',
        Authorization: 'Bearer token'
      }),
      body: JSON.stringify({
        message: 'Hej',
        session_id: 's1',
        approval_mode: 'trust',
        // Fladen følger med i kroppen (streamClient.ts:284). Assertionen blev
        // skrevet før feltet kom til, og stod derfor og fejlede på HEAD —
        // uskyldigt for eftertiden, men rødt for enhver der kørte suiten.
        surface: 'mobil',
        thinking_mode: 'fast',
        mode: 'code',
        model: 'deepseek-r1',
        provider_choice: 'ollama',
        research_mode: true,
        attachment_ids: [],
        client_message_id: ''
      })
    })
  )
})

it('reconnects from offset via subscribe when the socket drops mid-run', () => {
  jest.useFakeTimers()
  const onReconnecting = jest.fn()
  startStream(
    { config, sessionId: 's1', message: 'Hej' },
    { onEvent: jest.fn(), onReconnecting }
  )

  // modtag message_start (offset=1, run_id kendt) + en delta (offset=2)
  getListener('message_start')({
    data: JSON.stringify({
      type: 'message_start',
      message: {
        id: 'visible-x',
        model: 'deepseek',
        provider: 'ollama',
        lane: 'primary',
        session_id: 's1',
        usage: { input_tokens: 0, output_tokens: 0 }
      }
    })
  })
  getListener('content_block_delta')({
    data: JSON.stringify({
      type: 'content_block_delta',
      index: 0,
      delta: { type: 'text_delta', text: 'hi' }
    })
  })

  // socket dør (Android-baggrund) → skal planlægge reconnect, ikke fejle
  getListener('error')({ message: 'software caused connection abort' } as never)
  expect(onReconnecting).toHaveBeenCalledWith(1)

  jest.runOnlyPendingTimers()

  expect(EventSource).toHaveBeenCalledWith(
    'https://api.srvlab.dk/chat/runs/visible-x/subscribe?from_idx=2',
    expect.objectContaining({ method: 'GET' })
  )
  jest.useRealTimers()
})

it('genforbinder en tavs mobil-socket fra sidste log-offset, selv uden error-event', () => {
  jest.useFakeTimers()
  const onReconnecting = jest.fn()
  const control = startStream(
    { config, sessionId: 's1', message: 'Hej' },
    { onEvent: jest.fn(), onReconnecting }
  )
  getListener('message_start')({ data: JSON.stringify({
    type: 'message_start', message: { id: 'visible-stuck', model: 'm', provider: 'p', lane: 'primary', session_id: 's1', usage: { input_tokens: 0, output_tokens: 0 } }
  }) })
  jest.advanceTimersByTime(20_000)
  getListener('ping')({ data: JSON.stringify({ type: 'ping' }) })
  jest.advanceTimersByTime(20_000)
  expect(onReconnecting).not.toHaveBeenCalled()
  jest.advanceTimersByTime(5_000)
  expect(onReconnecting).toHaveBeenCalledWith(1)
  jest.advanceTimersByTime(500)
  expect(EventSource).toHaveBeenLastCalledWith(
    'https://api.srvlab.dk/chat/runs/visible-stuck/subscribe?from_idx=1',
    expect.objectContaining({ method: 'GET' })
  )
  control.abort()
  jest.useRealTimers()
})

it('stopper tavshedsvagten når runnet er afsluttet', () => {
  jest.useFakeTimers()
  const onReconnecting = jest.fn()
  startStream({ config, sessionId: 's1', message: 'Hej' }, { onEvent: jest.fn(), onReconnecting })
  getListener('message_stop')({ data: JSON.stringify({ type: 'message_stop' }) })
  jest.advanceTimersByTime(60_000)
  expect(onReconnecting).not.toHaveBeenCalled()
  expect(EventSource).toHaveBeenCalledTimes(1)
  jest.useRealTimers()
})

it.each([[404, 'unknown'], [410, 'pruned']] as const)(
  'HTTP %s reconciles as %s without synthetic completion',
  (status, reason) => {
  const onEvent = jest.fn()
  const onError = jest.fn()
  const onReconnecting = jest.fn()
  const onComplete = jest.fn()
  const onReconcile = jest.fn()
  startStream(
    { config, sessionId: 's1', message: 'Hej' },
    { onEvent, onError, onReconnecting, onComplete, onReconcile }
  )

  // run startede (run_id kendt) — vi backgrounder herefter
  getListener('message_start')({
    data: JSON.stringify({
      type: 'message_start',
      message: {
        id: 'visible-x',
        model: 'deepseek',
        provider: 'ollama',
        lane: 'primary',
        session_id: 's1',
        usage: { input_tokens: 0, output_tokens: 0 }
      }
    })
  })

  getListener('error')({ xhrStatus: status, message: 'run unavailable' } as never)

  expect(onError).not.toHaveBeenCalled()
  expect(onReconnecting).not.toHaveBeenCalled()
  expect(onComplete).not.toHaveBeenCalled()
  expect(onEvent).not.toHaveBeenCalledWith(expect.objectContaining({ type: 'message_stop' }))
  expect(onReconcile).toHaveBeenCalledWith(reason)
})

it.each([401, 403])('HTTP %s is an error, never completion', (status) => {
  const onEvent = jest.fn()
  const onError = jest.fn()
  const onComplete = jest.fn()
  const onReconcile = jest.fn()
  startStream(
    { config, sessionId: 's1', message: '', genoptag: { runId: 'visible-auth', fromIdx: 4 } },
    { onEvent, onError, onComplete, onReconcile }
  )
  getListener('error')({ xhrStatus: status, message: 'denied' } as never)
  expect(onError).toHaveBeenCalledTimes(1)
  expect(onComplete).not.toHaveBeenCalled()
  expect(onReconcile).not.toHaveBeenCalled()
  expect(onEvent).not.toHaveBeenCalled()
})

it('HTTP 503 retries the same run from the saved cursor', () => {
  jest.useFakeTimers()
  startStream(
    { config, sessionId: 's1', message: '', genoptag: { runId: 'visible-busy', fromIdx: 9 } },
    { onEvent: jest.fn(), onReconnecting: jest.fn() }
  )
  getListener('error')({ xhrStatus: 503, message: 'retry' } as never)
  jest.advanceTimersByTime(500)
  expect(EventSource).toHaveBeenLastCalledWith(
    'https://api.srvlab.dk/chat/runs/visible-busy/subscribe?from_idx=9',
    expect.objectContaining({ method: 'GET' })
  )
  jest.useRealTimers()
})

it('omits the authorization header when auth token is empty', () => {
  startStream(
    {
      config: { ...config, authToken: '' },
      sessionId: 's1',
      message: 'Hej'
    },
    { onEvent: jest.fn() }
  )

  expect(EventSource).toHaveBeenCalledWith(
    'https://api.srvlab.dk/chat/stream/v2',
    expect.objectContaining({
      // Ingen onRenderOffer og intet token: render-ack annonceres ikke
      // (en evne man ikke har, må ikke loves væk — se 'render-ack' nedenfor).
      headers: {
        Accept: 'text/event-stream',
        'Content-Type': 'application/json',
        'X-Jarvis-UI-Catalog': '1'
      }
    })
  )
})

// ─────────────────────────────────────────────────────────────────────────
// Fase 10, kriterium 3: «fences late old-generation callbacks»
//
// `attach()` kaldes igen ved hver genforbindelse, og den gamle EventSource'ens
// lyttere fjernes ALDRIG — kun `close()`. En sen frame fra en afloest kilde
// kunne derfor stadig taelle `offset` op, nulstille backoff'en og skrive i
// reduceren.
//
// `offset` er GENOPTAGELSES-MAERKET. Taelles den samme logiske frame to gange,
// springer naeste genforbindelse forbi indhold der aldrig blev vist — en tavs
// mangel i samtalen, ikke en fejl nogen ser.
// ─────────────────────────────────────────────────────────────────────────

describe('generations-hegn paa stroemmen', () => {
  /** Hver `new EventSource` faar sine EGNE lyttere, saa generationer kan skilles. */
  function medGenerationer() {
    const gen: { lyt: Record<string, Listener[]>; lukket: boolean }[] = []
    ;(EventSource as unknown as jest.Mock).mockImplementation(() => {
      const g = { lyt: {} as Record<string, Listener[]>, lukket: false }
      gen.push(g)
      return {
        addEventListener: (navn: string, fn: Listener) => {
          (g.lyt[navn] ||= []).push(fn)
        },
        close: () => { g.lukket = true }
      }
    })
    return {
      gen,
      fyr: (i: number, navn: string, event: unknown) => {
        for (const fn of gen[i]?.lyt[navn] ?? []) fn(event as never)
      }
    }
  }

  afterEach(() => {
    jest.useRealTimers()
    ;(EventSource as unknown as jest.Mock).mockImplementation(() => ({
      addEventListener: mockAddEventListener,
      close: mockClose
    }))
  })

  it('en AFLOEST kilde taeller ikke offset op', () => {
    jest.useFakeTimers()
    const { gen, fyr } = medGenerationer()
    const events: StreamEvent[] = []
    const ctrl = startStream(
      { config, message: 'hej' } as never,
      { onEvent: (e: StreamEvent) => { events.push(e) } } as never
    )

    // Generation 0 leverer to frames og laerer sit run_id.
    fyr(0, 'message_start', { data: JSON.stringify({
      type: 'message_start', message: { id: 'visible-1' } }) })
    fyr(0, 'content_block_delta', { data: JSON.stringify({
      type: 'content_block_delta', delta: { text: 'a' } }) })
    expect(ctrl.getOffset()).toBe(2)

    // Forbindelsen dør; klienten planlaegger en genforbindelse.
    fyr(0, 'error', { type: 'error', message: 'brud' })
    jest.advanceTimersByTime(5_000)
    expect(gen.length).toBe(2)

    const foer = ctrl.getOffset()
    // Den GAMLE kilde leverer en sen frame.
    fyr(0, 'content_block_delta', { data: JSON.stringify({
      type: 'content_block_delta', delta: { text: 'spoegelse' } }) })

    expect(ctrl.getOffset()).toBe(foer)
    expect(events.some((e) => JSON.stringify(e).includes('spoegelse'))).toBe(false)
    ctrl.abort()
  })

  it('den AKTUELLE kilde taeller stadig — hegnet maa ikke slukke stroemmen', () => {
    jest.useFakeTimers()
    const { gen, fyr } = medGenerationer()
    const events: StreamEvent[] = []
    const ctrl = startStream(
      { config, message: 'hej' } as never,
      { onEvent: (e: StreamEvent) => { events.push(e) } } as never
    )
    fyr(0, 'message_start', { data: JSON.stringify({
      type: 'message_start', message: { id: 'visible-1' } }) })
    fyr(0, 'error', { type: 'error', message: 'brud' })
    jest.advanceTimersByTime(5_000)
    expect(gen.length).toBe(2)

    const foer = ctrl.getOffset()
    fyr(1, 'content_block_delta', { data: JSON.stringify({
      type: 'content_block_delta', delta: { text: 'aegte' } }) })

    expect(ctrl.getOffset()).toBe(foer + 1)
    expect(events.some((e) => JSON.stringify(e).includes('aegte'))).toBe(true)
    ctrl.abort()
  })

  it('en AFLOEST kilde planlaegger ikke ENDNU en genforbindelse', () => {
    jest.useFakeTimers()
    const { gen, fyr } = medGenerationer()
    const ctrl = startStream(
      { config, message: 'hej' } as never,
      { onEvent: () => {} } as never
    )
    fyr(0, 'message_start', { data: JSON.stringify({
      type: 'message_start', message: { id: 'visible-1' } }) })
    fyr(0, 'error', { type: 'error', message: 'brud' })
    jest.advanceTimersByTime(5_000)
    expect(gen.length).toBe(2)

    // Den gamle fejler igen bagefter — to kilder paa samme run ville begge
    // taelle offset op.
    fyr(0, 'error', { type: 'error', message: 'sent brud' })
    jest.advanceTimersByTime(20_000)
    expect(gen.length).toBe(2)
    // Den aktuelle kilde er selv tavs: vagten må godt genforbinde DEN.
    jest.advanceTimersByTime(5_000)
    expect(gen.length).toBe(3)
    ctrl.abort()
  })
})

// ─────────────────────────────────────────────────────────────────────────
// Genoptagelses-maerket taeller KUN log-rammer (16/9-2026).
//
// Pings logges aldrig i run_event_log, men baade den live stroem og subscribe
// sender dem hvert 5. sekund i stilhed. Talte de med, sprang en genoptagelse
// efter N pings N aegte rammer over — tavst.
describe('genoptagelses-maerket', () => {
  const start = () => ({
    data: JSON.stringify({
      type: 'message_start',
      message: { id: 'visible-x', model: 'm', provider: 'p', lane: 'l', session_id: 's1', usage: { input_tokens: 0, output_tokens: 0 } }
    })
  })
  const delta = () => ({
    data: JSON.stringify({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'x' } })
  })
  const ping = () => ({ data: JSON.stringify({ type: 'ping' }) })

  it('pings taeller ikke med', () => {
    const ctrl = startStream({ config, sessionId: 's1', message: 'Hej' }, { onEvent: jest.fn() })
    getListener('message_start')(start())
    getListener('ping')(ping())
    getListener('ping')(ping())
    getListener('content_block_delta')(delta())
    getListener('ping')(ping())
    expect(ctrl.getOffset()).toBe(2)
  })

  it('gap-markoeren saetter maerket til serverens position', () => {
    const ctrl = startStream({ config, sessionId: 's1', message: 'Hej' }, { onEvent: jest.fn() })
    getListener('message_start')(start())
    getListener('system_event')({
      data: JSON.stringify({ type: 'system_event', kind: 'relay_gap', resume_idx: 800, detail: 'beskaaret' })
    })
    getListener('content_block_delta')(delta())
    expect(ctrl.getOffset()).toBe(801)
  })

  it('gap-markoer uden position (gammel server) taeller ikke som en ramme', () => {
    const ctrl = startStream({ config, sessionId: 's1', message: 'Hej' }, { onEvent: jest.fn() })
    getListener('message_start')(start())
    getListener('system_event')({ data: JSON.stringify({ type: 'system_event', kind: 'relay_gap' }) })
    expect(ctrl.getOffset()).toBe(1)
  })

  it('genforbindelse efter pings beder om det RIGTIGE indeks', () => {
    jest.useFakeTimers()
    startStream({ config, sessionId: 's1', message: 'Hej' }, { onEvent: jest.fn(), onReconnecting: jest.fn() })
    getListener('message_start')(start())
    for (let i = 0; i < 5; i++) getListener('ping')(ping())
    getListener('content_block_delta')(delta())
    getListener('error')({ message: 'software caused connection abort' } as never)
    jest.runOnlyPendingTimers()
    expect(EventSource).toHaveBeenLastCalledWith(
      'https://api.srvlab.dk/chat/runs/visible-x/subscribe?from_idx=2',
      expect.objectContaining({ method: 'GET' })
    )
    jest.useRealTimers()
  })
})


describe('render-ack', () => {
  it('sender X-Jarvis-Render-Ack: v1 kun når onRenderOffer findes', () => {
    startStream({ config, sessionId: 's1', message: 'hej' }, { onEvent: jest.fn(), onRenderOffer: jest.fn() })
    expect((EventSource as unknown as jest.Mock).mock.calls[0]![1].headers['X-Jarvis-Render-Ack']).toBe('v1')
    ;(EventSource as unknown as jest.Mock).mockClear()
    startStream({ config, sessionId: 's1', message: 'hej' }, { onEvent: jest.fn() })
    expect((EventSource as unknown as jest.Mock).mock.calls[0]![1].headers['X-Jarvis-Render-Ack']).toBeUndefined()
  })

  it('flade_ack_offer går til onRenderOffer — ikke onEvent, ikke offset', () => {
    const onEvent = jest.fn()
    const onRenderOffer = jest.fn()
    const control = startStream({ config, sessionId: 's1', message: 'hej' }, { onEvent, onRenderOffer })
    const offer = { type: 'flade_ack_offer', session_id: 's1', nonce: 'n' }
    getListener('flade_ack_offer')({ data: JSON.stringify(offer) })
    expect(onRenderOffer).toHaveBeenCalledWith(offer)
    expect(onEvent).not.toHaveBeenCalled()
    expect(control.getOffset()).toBe(0)
  })
})

it('dedup-replay-kvittering verificeres mod session og client_message_id', () => {
  const onDedupReceipt = jest.fn()
  const onRunId = jest.fn()
  const control = startStream(
    { config, sessionId: 's1', message: 'Hej', clientMessageId: 'outbox-1' },
    { onEvent: jest.fn(), onDedupReceipt, onRunId }
  )
  // Serverens replay-sekvens: skipped-sentinel, kvittering, stop.
  getListener('message_start')({ data: JSON.stringify({
    type: 'message_start',
    message: { id: 'skipped', model: 'm', provider: 'p', lane: 'l', session_id: 's1',
      usage: { input_tokens: 0, output_tokens: 0 } }
  }) })
  getListener('system_event')({ data: JSON.stringify({
    type: 'system_event', kind: 'dedup_receipt',
    payload: { version: 1, session_id: 's1', client_message_id: 'outbox-1',
      message_id: 'original-id', run_id: 'run-1', state: 'accepted', outcome: 'started' }
  }) })
  expect(onDedupReceipt).toHaveBeenCalledWith(expect.objectContaining({
    sessionId: 's1', clientMessageId: 'outbox-1', messageId: 'original-id', runId: 'run-1'
  }))
  // Skipped er aldrig et aktivt run.
  expect(onRunId).not.toHaveBeenCalled()
  expect(control.getRunId()).toBeNull()
})

it('dedup-kvittering med forkert binding kvitterer ikke', () => {
  const onDedupReceipt = jest.fn()
  startStream(
    { config, sessionId: 's1', message: 'Hej', clientMessageId: 'outbox-1' },
    { onEvent: jest.fn(), onDedupReceipt }
  )
  const gyldig = { version: 1, session_id: 's1', client_message_id: 'outbox-1',
    message_id: 'm1', run_id: 'run-1', state: 'accepted', outcome: 'started' }
  for (const payload of [
    { ...gyldig, session_id: 'anden' },
    { ...gyldig, client_message_id: 'outbox-2' },
    { ...gyldig, message_id: '' },
    { ...gyldig, version: 2 },
  ]) {
    getListener('system_event')({ data: JSON.stringify({
      type: 'system_event', kind: 'dedup_receipt', payload
    }) })
  }
  expect(onDedupReceipt).not.toHaveBeenCalled()
})

it('dedup-kvittering uden bevist accept kvitterer ikke (Codex-modproever)', () => {
  const onDedupReceipt = jest.fn()
  const onRunId = jest.fn()
  startStream(
    { config, sessionId: 's1', message: 'Hej', clientMessageId: 'outbox-1' },
    { onEvent: jest.fn(), onDedupReceipt, onRunId }
  )
  // Den faktiske server-SSE med state=accepted/run/outcome=started er
  // gyldig (testen ovenfor). Skift ALENE state til pending/appended —
  // eller goer felterne indbyrdes modstridende — og der maa vaere
  // nul callbacks: posten er ikke bevist accepteret.
  const basis = { version: 1, session_id: 's1', client_message_id: 'outbox-1',
    message_id: 'original-id', run_id: 'run-1', state: 'accepted', outcome: 'started' }
  for (const payload of [
    { ...basis, state: 'pending' },
    { ...basis, state: 'appended' },
    { ...basis, state: 'ukendt' },
    { ...basis, state: '' },
    { ...basis, run_id: '' },
    { ...basis, run_id: 'skipped' },
    { ...basis, outcome: '' },
    { ...basis, outcome: 'legacy_stream_started', run_id: '' },
    { ...basis, state: 'terminal', outcome: 'reply_skipped:ack' },
    { ...basis, state: 'terminal', run_id: '', outcome: 'started' },
    { ...basis, state: 'terminal', run_id: '', outcome: 'reply_skipped:' },
    { ...basis, message_id: 'skipped' },
  ]) {
    getListener('system_event')({ data: JSON.stringify({
      type: 'system_event', kind: 'dedup_receipt', payload
    }) })
  }
  expect(onDedupReceipt).not.toHaveBeenCalled()
  expect(onRunId).not.toHaveBeenCalled()
})

it('dokumenteret terminal og legacy-accept uden run kvitterer', () => {
  const onDedupReceipt = jest.fn()
  startStream(
    { config, sessionId: 's1', message: 'Hej', clientMessageId: 'outbox-1' },
    { onEvent: jest.fn(), onDedupReceipt }
  )
  for (const payload of [
    { version: 1, session_id: 's1', client_message_id: 'outbox-1',
      message_id: 'm1', run_id: '', state: 'terminal', outcome: 'reply_skipped:ack' },
    { version: 1, session_id: 's1', client_message_id: 'outbox-1',
      message_id: 'm1', run_id: '', state: 'accepted', outcome: 'legacy_first_frame' },
  ]) {
    getListener('system_event')({ data: JSON.stringify({
      type: 'system_event', kind: 'dedup_receipt', payload
    }) })
  }
  expect(onDedupReceipt).toHaveBeenCalledTimes(2)
})
