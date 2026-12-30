import { afterEach, describe, expect, it, vi } from 'vitest'
import { startTiming, type TurnTiming } from './turnTiming'
import { startStream, type StreamEvent } from './streamClient'

const cfg = { apiBaseUrl: 'https://timing.invalid', authToken: crypto.randomUUID() }
const stream = { ...cfg, sessionId: 's', message: 'PRIVATE', fileRefs: [{ path: '/test', rel: 'test' }],
  attachmentIds: ['a'], model: 'm', providerChoice: 'deepseek', thinkingMode: 'deep' as const }
const events = (id: string, session = 's') => [
  { type: 'message_start', message: { id: 'inner', session_id: session }, jarvis_tt: { trace_id: id, client_linked: true, run_id: 'outer' } },
  { type: 'content_block_start', index: 0, content_block: { type: 'tool_use', name: 'PRIVATE' } },
  { type: 'content_block_delta', index: 0, delta: { type: 'input_json_delta', partial_json: 'PRIVATE' } },
  { type: 'content_block_start', index: 1, content_block: { type: 'text', text: '' } },
  { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: ' ' } },
  { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'PRIVATE' },
    jarvis_tt: { trace_id: id, attempt: 2, block: 1, seq: 4 } },
]
function timing(session = 's', signal = new AbortController().signal, owner: typeof cfg = cfg) {
  return startTiming(owner, session, 'code', performance.now(), signal)(owner, session, 'code', 'generation')!
}
function begin(t: TurnTiming, frames = events(t.id)) {
  t.post()
  for (const e of frames) t.event(e as unknown as StreamEvent, performance.now())
}
function capture() {
  const post = vi.fn(async (_url: string, _init: RequestInit) => new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', post)
  return () => post.mock.calls.map(([url, init]) => {
    expect(url).toBe(cfg.apiBaseUrl + '/chat/turn-timeline/client')
    expect(init.method).toBe('POST')
    expect(String(init.body)).not.toContain('PRIVATE')
    expect(String(init.body)).not.toContain(cfg.authToken)
    return JSON.parse(String(init.body))
  })
}
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers() })

describe('per-submission client timeline', () => {
  it('only adds the trace id to the real stream POST and consumes no extra submission', async () => {
    const t = timing()
    const wire = vi.fn(async (_url: string, _init: RequestInit) => new Response('event: message_stop\ndata: {"type":"message_stop"}\n\n'))
    vi.stubGlobal('fetch', wire)
    for (const x of [undefined, t]) await new Promise<void>((resolve, reject) => {
      startStream({ ...stream, timing: x, mode: 'code' }, { onEvent: () => {}, onComplete: resolve, onError: reject })
    })
    expect(wire).toHaveBeenCalledTimes(2)
    const [normal, measured] = wire.mock.calls.map(call => call[1])
    expect(normal!.headers).toEqual(measured!.headers)
    const { trace_id, ...unchanged } = JSON.parse(String(measured!.body))
    expect(trace_id).toMatch(/^tt_[A-Za-z0-9_-]{22}$/)
    expect(JSON.stringify(unchanged)).toBe(normal!.body)
    t.close()
  })

  it('does not cross into a new session or credit a delayed DOM callback after leaving', () => {
    const reports = capture()
    const scope = new AbortController()
    const t = timing('s', scope.signal)
    begin(t)
    expect(JSON.stringify({ timing: t })).toBe('{}')
    scope.abort()
    t.finish('interrupted')
    expect(t.matches('generation', 1, 1)).toBe(false)
    expect(reports()).toEqual([])
  })

  it('keeps queue, mode, owner and generation isolated and rejects stale tickets', () => {
    const controller = new AbortController()
    const ticket = () => startTiming(cfg, 's', 'code', performance.now(), controller.signal)
    expect(ticket()(cfg, 's', 'chat', 'g')).toBeNull()
    expect(ticket()(cfg, 'other', 'code', 'g')).toBeNull()
    expect(ticket()({ ...cfg, authToken: crypto.randomUUID() }, 's', 'code', 'g')).toBeNull()
    const once = ticket()
    const t = once(cfg, 's', 'code', 'g')!
    expect(once(cfg, 's', 'code', 'g')).toBeNull()
    t.close()
    const stale = ticket()
    controller.abort()
    expect(stale(cfg, 's', 'code', 'g')).toBeNull()
  })

  it('correlates two owners’ turns independently and never credits the next delta or an old render', () => {
    const reports = capture()
    const a = timing(), b = timing('other', undefined, { ...cfg, authToken: crypto.randomUUID() })
    begin(a)
    begin(b, events(b.id, 'other'))
    expect(a.matches('generation', 1, 1)).toBe(true)
    expect(a.matches('generation', 1, 0)).toBe(false)
    expect(a.matches('generation', 1, 8)).toBe(false)
    expect(a.matches('old', 1, 1)).toBe(false)
    expect(a.matches('generation', 0, 1)).toBe(false)
    b.finish('interrupted')
    a.finish('reconnect')
    a.finish('replay')
    expect(a.matches('generation', 1, 1)).toBe(false)
    expect(reports()).toEqual([
      expect.objectContaining({ trace_id: b.id, session_id: 'other', flags: expect.objectContaining({ late: true }) }),
      expect.objectContaining({ trace_id: a.id, session_id: 's', flags: expect.objectContaining({ reconnect: true }) }),
    ])
    expect(a.id).not.toBe(b.id)
    for (const report of reports()) {
      expect(report.matched).toEqual({ attempt: 2, block: 1, seq: 4 })
      expect(report.marks_ms.c3).toBeNull()
    }
  })

  it('ignores a foreign handshake, missing link, wrong session and foreign markers', () => {
    const reports = capture()
    for (const change of ['foreign', 'unlinked', 'session', 'mismatch']) {
      const t = timing()
      const frames = events(t.id)
      if (change === 'foreign') frames[0]!.jarvis_tt!.trace_id = 'foreign'
      if (change === 'unlinked') frames[0]!.jarvis_tt!.client_linked = false
      if (change === 'session') frames[0]!.message!.session_id = 'foreign'
      if (change === 'mismatch') frames.at(-1)!.jarvis_tt!.block = 0
      begin(t, frames)
      t.complete()
    }
    expect(reports()).toHaveLength(1)
    expect(reports()[0].matched).toBeNull()
    expect(reports()[0].marks_ms.c2).toBeNull()
    expect(reports()[0].flags.late).toBe(true)
  })

  it('retains the hidden interval even if visibility returns and rejects a replay', () => {
    const reports = capture()
    const t = timing()
    const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    visibility.mockRestore()
    begin(t)
    t.event(events(t.id)[0] as unknown as StreamEvent, performance.now())
    expect(reports()[0].flags).toEqual({ hidden: true, replay: true, reconnect: false, late: false, out_of_view: false })
    expect(reports()[0].marks_ms.c3).toBeNull()
  })

  it('keeps a late paced block eligible beyond transport stop, then expires it', () => {
    vi.useFakeTimers()
    const reports = capture()
    const t = timing()
    begin(t)
    t.complete()
    vi.advanceTimersByTime(29_000)
    expect(t.matches('generation', 1, 1)).toBe(true)
    expect(reports()).toHaveLength(0)
    vi.advanceTimersByTime(1000)
    expect(reports()[0].flags.late).toBe(true)
    expect(reports()[0].marks_ms.c3).toBeNull()
    expect(t.matches('generation', 1, 1)).toBe(false)
  })
})
