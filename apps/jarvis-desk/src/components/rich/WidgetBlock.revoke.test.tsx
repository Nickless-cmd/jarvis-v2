import { MessageChannel } from 'node:worker_threads'
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { WidgetBlock, WidgetPrompt } from './WidgetBlock'

const liveHtml = `<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
</head><body>
<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script>
<div id="live-panel">LIVE-WIDGET-INDHOLD</div>
</body></html>`

const fetchBlobSpy = vi.hoisted(() => vi.fn())

vi.mock('../../lib/api', () => ({
  fetchBlobWithAuth: (...args: unknown[]) => fetchBlobSpy(...args),
}))

function createSseStream() {
  const enc = new TextEncoder()
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c
    },
  })
  return {
    response: new Response(stream, {
      status: 200,
      headers: { 'Content-Type': 'text/event-stream' },
    }),
    push(frame: Record<string, unknown>) {
      controller.enqueue(enc.encode(`data: ${JSON.stringify(frame)}\n\n`))
    },
    pushRaw(raw: string) {
      controller.enqueue(enc.encode(raw))
    },
    close() {
      controller.close()
    },
  }
}

function extractBridgeToken(srcdoc: string): string {
  const m = /type: 'jarvis-bridge-init', token: ("[^"]+")/.exec(srcdoc)
  expect(m).not.toBeNull()
  return JSON.parse(m![1]!) as string
}

function connectChannel(source: Window, token: string) {
  const channel = new MessageChannel()
  const port1 = channel.port1 as unknown as MessagePort
  const port2 = channel.port2 as unknown as MessagePort
  const received: unknown[] = []
  port2.onmessage = (e: MessageEvent) => received.push(e.data)
  act(() => {
    window.dispatchEvent(new MessageEvent('message', {
      source,
      data: { type: 'jarvis-bridge-init', token },
      ports: [port1],
    }))
  })
  return {
    port1,
    port2,
    received,
    close() {
      port1.close()
      port2.close()
    },
  }
}

beforeEach(() => {
  fetchBlobSpy.mockReset()
  fetchBlobSpy.mockImplementation(async () => ({
    size: liveHtml.length,
    text: async () => liveHtml,
  }))
  const meta = document.createElement('meta')
  meta.setAttribute('data-revoke-test', '')
  meta.httpEquiv = 'Content-Security-Policy'
  meta.content = "frame-src 'none'"
  document.head.append(meta)
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.head.querySelector('meta[data-revoke-test]')?.remove()
})

it('row 48: mid-stream revoked frame clears live widget, unmounts iframe, closes port and blocks trailing frames/prompts', async () => {
  const sse = createSseStream()
  let capturedSignal: AbortSignal | undefined
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
    capturedSignal = init?.signal ?? undefined
    return sse.response
  })
  vi.stubGlobal('fetch', fetchMock)

  const prompts = vi.fn(() => ({ status: 'delivered' as const, retryable: false as const }))
  const config = { apiBaseUrl: 'https://api.test', authToken: 'live-token' }
  const view = render(
    <WidgetPrompt.Provider value={prompts}>
      <WidgetBlock block={{ attachment_id: 'a1', filename: 'sys.html' }} config={config} />
    </WidgetPrompt.Provider>,
  )

  const iframe = await waitFor(() => {
    const el = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(el?.srcdoc).toContain('jarvis-bridge-init')
    expect(el?.srcdoc).toContain('LIVE-WIDGET-INDHOLD')
    expect(el?.dataset.widgetProjection).toBe('live')
    return el!
  })

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
  const [rawUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit]
  const parsedUrl = new URL(rawUrl)
  expect(parsedUrl.pathname).toBe('/widgets/live/system')
  expect(parsedUrl.searchParams.get('instans')).toBe('widget-1')
  expect(parsedUrl.searchParams.get('attachment')).toBe('a1')
  expect((init.headers as Record<string, string>).Authorization).toBe('Bearer live-token')

  const token = extractBridgeToken(iframe.srcdoc)
  const bridge = connectChannel(iframe.contentWindow!, token)
  try {
    expect(bridge.port1.onmessage).toBeTypeOf('function')

    // Live data arrives while subscribed.
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 1,
      type: 'data',
      data: { load1: 0.42, payload: 'FOELSOMT-LIVE-48' },
    })

    await waitFor(() => expect(bridge.received).toHaveLength(1))
    expect(bridge.received[0]).toEqual({
      type: 'jarvis-live',
      ramme: 'data',
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 1,
      data: { load1: 0.42, payload: 'FOELSOMT-LIVE-48' },
    })
    expect(screen.queryByTestId('widget-live-stale')).toBeNull()

    // Positive control: bridge accepts a valid prompt while subscribed.
    bridge.port2.postMessage({
      type: 'jarvis-widget-prompt',
      tekst: 'status før revoke',
      maerke: '[fra widget]',
    })
    await waitFor(() => expect(prompts).toHaveBeenCalledTimes(1))

    // Revoke arrives mid-stream followed immediately by a trailing data frame.
    sse.pushRaw(
      'data: {"kilde":"system","instans":"widget-1","epoch":"ep-1","revision":0,"type":"revoked"}\n\n' +
      'data: {"kilde":"system","instans":"widget-1","epoch":"ep-1","revision":2,"type":"data","data":{"load1":0.99,"payload":"EFTER-REVOKE"}}\n\n',
    )

    await waitFor(() => {
      expect(view.container.querySelector('iframe')).toBeNull()
      expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
    })

    expect(view.container.innerHTML).not.toContain('LIVE-WIDGET-INDHOLD')
    expect(view.container.innerHTML).not.toContain('FOELSOMT-LIVE-48')
    expect(view.container.innerHTML).not.toContain('EFTER-REVOKE')
    expect(screen.queryByTestId('widget-live-stale')).toBeNull()
    expect(capturedSignal?.aborted).toBe(true)
    expect(bridge.port1.onmessage).toBeNull()

    // Neither the revoked frame nor the trailing data frame reached the sandbox.
    await new Promise((r) => setTimeout(r, 30))
    expect(bridge.received).toHaveLength(1)

    // Prompts sent on the old port after revoke are ignored.
    bridge.port2.postMessage({
      type: 'jarvis-widget-prompt',
      tekst: 'efter revoke',
      maerke: '[fra widget]',
    })
    await new Promise((r) => setTimeout(r, 30))
    expect(prompts).toHaveBeenCalledTimes(1)

    // No reconnect attempt after revocation.
    expect(fetchMock).toHaveBeenCalledTimes(1)
  } finally {
    bridge.close()
  }
})

it('row 48: HTTP 403 on reconnect after live data clears widget, removes stale banner and stops retrying', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const sse = createSseStream()
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(sse.response)
    .mockResolvedValueOnce(new Response(null, { status: 403 }))
  vi.stubGlobal('fetch', fetchMock)

  const config = { apiBaseUrl: 'https://api.test', authToken: 'live-token' }
  const view = render(
    <WidgetBlock block={{ attachment_id: 'a1', filename: 'sys.html' }} config={config} />,
  )

  const iframe = await waitFor(() => {
    const el = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(el?.srcdoc).toContain('jarvis-bridge-init')
    return el!
  })
  const token = extractBridgeToken(iframe.srcdoc)
  const bridge = connectChannel(iframe.contentWindow!, token)
  try {
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 1,
      type: 'data',
      data: { load1: 0.25 },
    })
    await waitFor(() => expect(bridge.received).toHaveLength(1))

    // Connection drops; reconnect receives HTTP 403 revocation.
    sse.close()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1100)
    })

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2)
      expect(view.container.querySelector('iframe')).toBeNull()
      expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
    })

    expect(screen.queryByTestId('widget-live-stale')).toBeNull()
    expect(bridge.port1.onmessage).toBeNull()

    // Confirm no further reconnect attempts happen after 403.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000)
    })
    expect(fetchMock).toHaveBeenCalledTimes(2)
  } finally {
    bridge.close()
  }
})

it('row 48: mid-stream revoke before handshake clears buffered live frame and rejects late handshake', async () => {
  const sse = createSseStream()
  vi.stubGlobal('fetch', vi.fn(async () => sse.response))

  const config = { apiBaseUrl: 'https://api.test', authToken: 'live-token' }
  const view = render(
    <WidgetBlock block={{ attachment_id: 'a1', filename: 'sys.html' }} config={config} />,
  )

  const iframe = await waitFor(() => {
    const el = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(el?.srcdoc).toContain('jarvis-bridge-init')
    return el!
  })
  const iframeWindow = iframe.contentWindow!
  const token = extractBridgeToken(iframe.srcdoc)

  // Live data arrives and is buffered in WidgetBlock before any handshake,
  // then revocation arrives before handshake.
  sse.push({
    kilde: 'system',
    instans: 'widget-1',
    epoch: 'ep-1',
    revision: 1,
    type: 'data',
    data: { payload: 'BUFFERED-BEFORE-REVOKE' },
  })
  sse.push({
    kilde: 'system',
    instans: 'widget-1',
    epoch: 'ep-1',
    revision: 0,
    type: 'revoked',
  })

  await waitFor(() => {
    expect(view.container.querySelector('iframe')).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
  })

  // A late handshake with the previously issued token must fail and leak 0 frames.
  const lateBridge = connectChannel(iframeWindow, token)
  try {
    expect(lateBridge.port1.onmessage).toBeNull()
    await new Promise((r) => setTimeout(r, 30))
    expect(lateBridge.received).toEqual([])
  } finally {
    lateBridge.close()
  }
})

it('row 48: foreign revoked frame for another instance does not clear our live widget, own revoke does', async () => {
  const sse = createSseStream()
  vi.stubGlobal('fetch', vi.fn(async () => sse.response))

  const config = { apiBaseUrl: 'https://api.test', authToken: 'live-token' }
  const view = render(
    <WidgetBlock block={{ attachment_id: 'a1', filename: 'sys.html' }} config={config} />,
  )

  const iframe = await waitFor(() => {
    const el = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(el?.srcdoc).toContain('jarvis-bridge-init')
    return el!
  })
  const bridge = connectChannel(iframe.contentWindow!, extractBridgeToken(iframe.srcdoc))
  try {
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 1,
      type: 'data',
      data: { load1: 0.1 },
    })
    await waitFor(() => expect(bridge.received).toHaveLength(1))

    // Foreign instance revoke must be ignored; our next data revision still arrives.
    sse.push({
      kilde: 'system',
      instans: 'other-widget',
      epoch: 'ep-1',
      revision: 0,
      type: 'revoked',
    })
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 2,
      type: 'data',
      data: { load1: 0.2 },
    })
    await waitFor(() => expect(bridge.received).toHaveLength(2))
    expect(view.container.querySelector('iframe.rv-widget')).not.toBeNull()

    // Own instance revoke clears the widget.
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 0,
      type: 'revoked',
    })
    await waitFor(() => {
      expect(view.container.querySelector('iframe')).toBeNull()
      expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
    })
  } finally {
    bridge.close()
  }
})

it('row 48: revoked widget stays cleared across parent rerender with equivalent config', async () => {
  const sse = createSseStream()
  const fetchMock = vi.fn(async () => sse.response)
  vi.stubGlobal('fetch', fetchMock)

  const view = render(
    <WidgetBlock
      block={{ attachment_id: 'a1', filename: 'sys.html' }}
      config={{ apiBaseUrl: 'https://api.test', authToken: 'live-token' }}
    />,
  )

  const iframe = await waitFor(() => {
    const el = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(el?.srcdoc).toContain('jarvis-bridge-init')
    return el!
  })
  const bridge = connectChannel(iframe.contentWindow!, extractBridgeToken(iframe.srcdoc))
  try {
    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 1,
      type: 'data',
      data: { load1: 0.5 },
    })
    await waitFor(() => expect(bridge.received).toHaveLength(1))

    sse.push({
      kilde: 'system',
      instans: 'widget-1',
      epoch: 'ep-1',
      revision: 0,
      type: 'revoked',
    })
    await waitFor(() => {
      expect(view.container.querySelector('iframe')).toBeNull()
      expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
    })

    // Parent rerenders with a fresh config object carrying the same URL + token.
    view.rerender(
      <WidgetBlock
        block={{ attachment_id: 'a1', filename: 'sys.html' }}
        config={{ apiBaseUrl: 'https://api.test', authToken: 'live-token' }}
      />,
    )
    await new Promise((r) => setTimeout(r, 30))

    expect(view.container.querySelector('iframe')).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('Live-fladen er ikke længere tilgængelig.')
    expect(fetchBlobSpy).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  } finally {
    bridge.close()
  }
})
