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
      { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
      { onEvent: () => {}, onComplete: resolve },
    ))
    expect(UI_CATALOG_VERSION).toBe(1)
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect((init.headers as Record<string, string>)['X-Jarvis-UI-Catalog']).toBe('1')
  })
})
