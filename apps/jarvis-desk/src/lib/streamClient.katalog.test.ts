import { describe, expect, it, vi } from 'vitest'
import { startStream, UI_CATALOG_VERSION } from './streamClient'

describe('UI-katalog-handshake (scenarie 90)', () => {
  it('annoncerer klientens katalogversion i stream-requesten', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(new ReadableStream({ start(c) {
      c.enqueue(new TextEncoder().encode('event: message_stop\ndata: {"type":"message_stop"}\n\n'))
      c.close()
    } }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await new Promise<void>((resolve) => startStream(
      { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi', selectedSurface: { run_id: 'r', surface_id: 'surface', revision: 1 } },
      { onEvent: () => {}, onComplete: resolve },
    ))
    expect(UI_CATALOG_VERSION).toBe(1)
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect((init.headers as Record<string, string>)['X-Jarvis-UI-Catalog']).toBe('1')
    expect(JSON.parse(String(init.body)).selected_surface).toEqual({ run_id: 'r', surface_id: 'surface', revision: 1 })
  })

  it('annoncerer også versionen på genoptagelsen (GET subscribe)', async () => {
    const hoved: Array<{ url: string; headers: Record<string, string> }> = []
    const sse = (frames: string[]) => new Response(new ReadableStream({ start(c) {
      for (const f of frames) c.enqueue(new TextEncoder().encode(f))
      c.close()
    } }), { status: 200 })
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      hoved.push({ url: String(url), headers: (init?.headers ?? {}) as Record<string, string> })
      return hoved.length === 1
        ? sse(['event: message_start\ndata: {"type":"message_start","message":{"id":"r1","model":"m","provider":"p","lane":"l","session_id":"s","usage":{"input_tokens":0,"output_tokens":0}}}\n\n'])
        : sse(['event: message_stop\ndata: {"type":"message_stop"}\n\n'])
    })
    vi.stubGlobal('fetch', fetchMock)
    await new Promise<void>((resolve) => startStream(
      { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
      { onEvent: () => {}, onInterrupted: resolve, onComplete: resolve, onError: () => resolve() },
    ))
    const genoptagelse = hoved.find((k) => k.url.includes('/subscribe'))
    expect(genoptagelse, 'genoptagelsen skete').toBeTruthy()
    expect(genoptagelse!.headers['X-Jarvis-UI-Catalog']).toBe('1')
  })

  it('followRun (/chat/sessions/{id}/live) annoncerer versionen', async () => {
    const { followRun } = await import('./apiRealtime')
    const fetchMock = vi.fn().mockResolvedValue(new Response(new ReadableStream({ start(c) { c.close() } }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const ctl = followRun({ apiBaseUrl: 'http://t', authToken: 'tok' } as never, 's1', () => {}, () => {})
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled())
    ctl.abort?.()
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toContain('/chat/sessions/s1/live')
    expect((init.headers as Record<string, string>)['X-Jarvis-UI-Catalog']).toBe('1')
  })
})

describe('UI-katalog-handshake: server -> klient', () => {
  const kør = async (hdr: Record<string, string>) => {
    const svar: Array<{ mode: string; supported: number[] }> = []
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(new ReadableStream({ start(c) {
      c.enqueue(new TextEncoder().encode('event: message_stop\ndata: {"type":"message_stop"}\n\n'))
      c.close()
    } }), { status: 200, headers: hdr })))
    await new Promise<void>((resolve) => startStream(
      { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
      { onEvent: () => {}, onComplete: resolve, onCatalogHandshake: (s) => svar.push(s) },
    ))
    return svar
  }
  it('modtager understoettet (cards) fra serveren', async () => {
    expect(await kør({ 'X-Jarvis-UI-Catalog-Mode': 'cards', 'X-Jarvis-UI-Catalog-Supported': '1' }))
      .toEqual([{ mode: 'cards', supported: [1] }])
  })
  it('modtager fallback (text) fra serveren', async () => {
    expect(await kør({ 'X-Jarvis-UI-Catalog-Mode': 'text', 'X-Jarvis-UI-Catalog-Supported': '1' }))
      .toEqual([{ mode: 'text', supported: [1] }])
  })
  it('aeldre server uden svar-header: ingen callback', async () => {
    expect(await kør({})).toEqual([])
  })
})
