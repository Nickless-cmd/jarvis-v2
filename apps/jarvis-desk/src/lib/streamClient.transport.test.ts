import { afterEach, describe, expect, it, vi } from 'vitest'
import { startStream } from './streamClient'
import { initialStreamState, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const frames = [
  { type: 'message_start', message: { id: 'run-transport', model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } } },
  { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', code_answer_start: true, phase: 'final_answer' } },
  { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Svar før brud. ' } },
  { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Resten af svaret.' } },
  { type: 'message_stop' },
] as StreamEvent[]

function response(events: StreamEvent[], failure?: Error): Response {
  let index = 0
  return new Response(new ReadableStream({
    pull(controller) {
      const event = events[index++]
      if (event) controller.enqueue(new TextEncoder().encode(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`))
      else if (failure) controller.error(failure)
      else controller.close()
    },
  }))
}

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe('stream body transport failures keep the same turn', () => {
  it('keeps a known run attached through a longer outage and stops retries on user abort', async () => {
    vi.useFakeTimers()
    const fetchMock = vi.fn().mockResolvedValueOnce(response(frames.slice(0, 3)))
      .mockRejectedValue(new TypeError('offline'))
    vi.stubGlobal('fetch', fetchMock)
    const onInterrupted = vi.fn(), onComplete = vi.fn(), onError = vi.fn()
    const control = startStream({ apiBaseUrl: 'http://test', authToken: null, sessionId: 's', message: 'hej' }, {
      onEvent: () => {}, onInterrupted, onComplete, onError,
    })
    await vi.advanceTimersByTimeAsync(65_000)
    expect(onInterrupted).not.toHaveBeenCalled()
    expect(onComplete).not.toHaveBeenCalled()
    expect(onError).not.toHaveBeenCalled()
    expect(control.getRunId()).toBe('run-transport')
    expect(fetchMock.mock.calls.length).toBeGreaterThan(6)
    expect(fetchMock.mock.calls.length).toBeLessThan(12)
    control.abort()
    const calls = fetchMock.mock.calls.length
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetchMock.mock.calls).toHaveLength(calls)
  })

  it.each([1, 3])('resumes actual read failures at cursor %s without completing or detaching', async (cut) => {
    vi.useFakeTimers()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(response(frames.slice(0, cut), new TypeError('network stream lost')))
      .mockResolvedValueOnce(response(frames.slice(cut)))
    vi.stubGlobal('fetch', fetchMock)
    let state = initialStreamState()
    let beforeResume = state
    const onError = vi.fn(), onComplete = vi.fn(), onInterrupted = vi.fn()
    const onReconnecting = vi.fn(() => { beforeResume = state })
    const control = startStream({ apiBaseUrl: 'http://test', authToken: null, sessionId: 's', message: 'hej' }, {
      onEvent: e => { state = streamReducer(state, e) }, onError, onComplete, onInterrupted, onReconnecting,
    })
    await vi.advanceTimersByTimeAsync(2000)
    expect(onError).not.toHaveBeenCalled()
    expect(onInterrupted).not.toHaveBeenCalled()
    expect(onReconnecting).toHaveBeenCalledOnce()
    expect(onComplete).toHaveBeenCalledOnce()
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls[1]![0]).toContain(`/chat/runs/run-transport/subscribe?from_idx=${cut}`)
    expect(fetchMock.mock.calls[1]![1].method).toBe('GET')
    expect(state.turId).toBe(beforeResume.turId)
    expect(state.turStart).toBe(beforeResume.turStart)
    const expected = frames.reduce(streamReducer, initialStreamState())
    expect(state.status).toBe(expected.status)
    expect(state.activeRunId).toBe(expected.activeRunId)
    expect(state.finalAnswerStarted).toBe(expected.finalAnswerStarted)
    expect(state.blocks.map(b => ({ ...b, blokId: undefined }))).toEqual(
      expected.blocks.map(b => ({ ...b, blokId: undefined })),
    )
    control.abort()
  })

  it('an AbortError from the response body is not a user cancellation', async () => {
    vi.useFakeTimers()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(response(frames.slice(0, 3), new DOMException('connection aborted', 'AbortError')))
      .mockResolvedValueOnce(response(frames.slice(3)))
    vi.stubGlobal('fetch', fetchMock)
    const events: StreamEvent[] = []
    const onComplete = vi.fn(), onError = vi.fn()
    const control = startStream({ apiBaseUrl: 'http://test', authToken: null, sessionId: 's', message: 'hej' }, {
      onEvent: e => events.push(e), onComplete, onError,
    })
    await vi.advanceTimersByTimeAsync(2000)
    expect(events).toEqual(frames)
    expect(onComplete).toHaveBeenCalledOnce()
    expect(onError).not.toHaveBeenCalled()
    control.abort()
  })

  it('a temporary 503 with structured detail during resume keeps retrying the same cursor', async () => {
    vi.useFakeTimers()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(response(frames.slice(0, 3)))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'stream_unavailable' }), { status: 503 }))
      .mockResolvedValueOnce(response(frames.slice(3)))
    vi.stubGlobal('fetch', fetchMock)
    const onError = vi.fn(), onComplete = vi.fn()
    const control = startStream({ apiBaseUrl: 'http://test', authToken: null, sessionId: 's', message: 'hej' }, {
      onEvent: () => {}, onError, onComplete,
    })
    await vi.advanceTimersByTimeAsync(3000)
    expect(onError).not.toHaveBeenCalled()
    expect(onComplete).toHaveBeenCalledOnce()
    expect(fetchMock.mock.calls.slice(1).map(call => call[0])).toEqual([
      'http://test/chat/runs/run-transport/subscribe?from_idx=3',
      'http://test/chat/runs/run-transport/subscribe?from_idx=3',
    ])
    control.abort()
  })
})
