import { describe, expect, it, vi } from 'vitest'
import * as capture from './streamCapture'
import { naesteVandmaerke, startStream } from './streamClient'

function response(frames: string[]): Response {
  const body = new ReadableStream({ start(c) {
    const enc = new TextEncoder()
    for (const frame of frames) c.enqueue(enc.encode(frame))
    c.close()
  } })
  return new Response(body, { status: 200 })
}

describe('render ack connection frames', () => {
  it('does not count the private offer as a replay-log frame', () => {
    expect(naesteVandmaerke(7, { type: 'flade_ack_offer' })).toBe(7)
  })

  it('does not record or dispatch an offer through the normal event handler', async () => {
    const record = vi.spyOn(capture, 'optag')
    const events: unknown[] = []
    const offers: unknown[] = []
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([
      'event: flade_ack_offer\ndata: {"type":"flade_ack_offer","nonce":"synthetic-only"}\n\n',
      'event: message_stop\ndata: {"type":"message_stop"}\n\n',
    ])))
    await new Promise<void>((resolve) => startStream(
      { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
      { onEvent: e => events.push(e), onRenderOffer: (o: unknown) => offers.push(o), onComplete: resolve },
    ))
    expect(offers).toHaveLength(1)
    expect(events).toHaveLength(1)
    expect(record.mock.calls.some(([, data]) => data.includes('synthetic-only'))).toBe(false)
    record.mockRestore()
  })
})

it('does not expose malformed offer data through protocol errors', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([
    'event: flade_ack_offer\ndata: {"nonce":"synthetic-only",INVALID}\n\n',
  ])))
  const error = await new Promise<unknown>(resolve => startStream(
    { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
    { onEvent: () => {}, onError: resolve },
  ))
  const e = error as { message?: string; cause?: { message?: string }; context?: unknown }
  expect(JSON.stringify([e.message, e.cause?.message, e.context])).not.toContain('synthetic-only')
})

it('does not expose a private offer missing its type through protocol errors', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([
    'event: flade_ack_offer\ndata: {"nonce":"synthetic-only"}\n\n',
  ])))
  const error = await new Promise<unknown>(resolve => startStream(
    { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
    { onEvent: () => {}, onError: resolve },
  ))
  expect(JSON.stringify(error)).not.toContain('synthetic-only')
})

it('does not leak a private offer through a failing consumer', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([
    'event: flade_ack_offer\ndata: {"type":"flade_ack_offer","nonce":"synthetic-only"}\n\n',
    'event: message_stop\ndata: {"type":"message_stop"}\n\n',
  ])))
  const errors: unknown[] = []
  await new Promise<void>(resolve => startStream(
    { apiBaseUrl: 'http://t', authToken: null, sessionId: 's', message: 'hi' },
    { onEvent: () => {}, onRenderOffer: () => { throw new Error('synthetic-only') }, onError: e => errors.push(e), onComplete: resolve },
  ))
  expect(JSON.stringify(errors)).not.toContain('synthetic-only')
})

it('advertises the capability only for an authenticated interested client', async () => {
  const fetchMock = vi.fn().mockResolvedValue(response([
    'event: message_stop\ndata: {"type":"message_stop"}\n\n',
  ]))
  vi.stubGlobal('fetch', fetchMock)
  await new Promise<void>(resolve => startStream(
    { apiBaseUrl: 'http://t', authToken: 'synthetic-only', sessionId: 's', message: 'hi' },
    { onEvent: () => {}, onRenderOffer: () => {}, onComplete: resolve },
  ))
  expect(fetchMock.mock.calls[0]![1].headers['X-Jarvis-Render-Ack']).toBe('v1')
})
