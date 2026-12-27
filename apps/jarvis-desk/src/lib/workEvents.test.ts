import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { subscribeWorkEvents, subscribeWorkRefresh } from './workEvents'
import { openEventSocket } from './api'
vi.mock('./api', () => ({ openEventSocket: vi.fn() }))
type Socket = { onmessage: ((e: { data: string }) => void) | null; onclose: ((event?: {code: number}) => void) | null; onopen: (() => void) | null; onerror: (() => void) | null; close: ReturnType<typeof vi.fn> }
const sockets: Socket[] = []
const cfg = { apiBaseUrl: 'http://example', authToken: 'secret' }
beforeEach(() => {
  vi.useFakeTimers(); sockets.length = 0
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
  vi.mocked(openEventSocket).mockImplementation(() => { const ws: Socket = { onmessage: null, onclose: null, onopen: null, onerror: null, close: vi.fn() }; sockets.push(ws); return ws as unknown as WebSocket })
})
afterEach(() => { vi.useRealTimers(); vi.clearAllMocks() })
describe('Arbejdes fælles hændelsesforbindelse', () => {
  it('keeps only explicit background consumers live and resyncs foreground on return', () => {
    const front = vi.fn(), back = vi.fn(), resume = vi.fn()
    const offFront = subscribeWorkEvents(cfg, front, resume)
    const offBack = subscribeWorkEvents(cfg, back, undefined, { background: true })
    expect(sockets).toHaveLength(1)
    const ws = sockets[0]!
    Object.assign(ws, { readyState: 1 })
    ws.onopen!()
    const setVisibility = (value: string) => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, value })
      document.dispatchEvent(new Event('visibilitychange'))
    }
    setVisibility('hidden')
    ws.onmessage!({ data: JSON.stringify({ kind: 'notifikation.agent' }) })
    expect(front).not.toHaveBeenCalled()
    expect(back).toHaveBeenCalledOnce()
    expect(ws.close).not.toHaveBeenCalled()
    setVisibility('visible')
    expect(resume).toHaveBeenCalledOnce()
    expect(sockets).toHaveLength(1)
    setVisibility('hidden')
    offBack()
    expect(ws.close).toHaveBeenCalledOnce()
    offFront()
  })
  it('deler én forbindelse, ignorerer ping og lukker først når sidste abonnent forlader den', () => {
    const a=vi.fn(), b=vi.fn(); const offA=subscribeWorkEvents(cfg,a); const offB=subscribeWorkEvents(cfg,b)
    expect(sockets).toHaveLength(1)
    sockets[0]!.onmessage!({data: JSON.stringify({type:'ping'})})
    expect(a).not.toHaveBeenCalled()
    sockets[0]!.onmessage!({data: JSON.stringify({id:3,kind:'runtime.done',family:'runtime'})})
    expect(a).toHaveBeenCalledOnce(); expect(b).toHaveBeenCalledOnce()
    offA(); expect(sockets[0]!.close).not.toHaveBeenCalled()
    offB(); expect(sockets[0]!.close).toHaveBeenCalledOnce()
  })
  it('lukker skjult og genopretter med besked om at hente frisk status', () => {
    const reconnect=vi.fn(); const off=subscribeWorkEvents(cfg,vi.fn(),reconnect)
    sockets[0]!.onopen!()
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' }); document.dispatchEvent(new Event('visibilitychange'))
    expect(sockets[0]!.close).toHaveBeenCalledOnce()
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' }); document.dispatchEvent(new Event('visibilitychange'))
    expect(sockets).toHaveLength(2); sockets[1]!.onopen!(); expect(reconnect).toHaveBeenCalledOnce(); off()
  })
  it('genopretter efter brud uden parallelle forbindelser', () => {
    const reconnect=vi.fn(); const off=subscribeWorkEvents(cfg,vi.fn(),reconnect)
    sockets[0]!.onopen!(); sockets[0]!.onclose!({code:1006}); vi.advanceTimersByTime(1000)
    expect(sockets).toHaveLength(2); sockets[1]!.onopen!(); expect(reconnect).toHaveBeenCalledOnce(); off()
  })
  it('samler en byge hændelser og ignorerer irrelevante familier', () => {
    const refresh=vi.fn(); const off=subscribeWorkRefresh(cfg, refresh, ['approval'], 3000)
    sockets[0]!.onmessage!({data: JSON.stringify({kind:'tool.completed',family:'tool'})})
    expect(refresh).not.toHaveBeenCalled()
    for (let i=0; i<20; i++) sockets[0]!.onmessage!({data: JSON.stringify({kind:'approval.created',family:'approval'})})
    expect(refresh).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(3000); expect(refresh).toHaveBeenCalledTimes(2)
    off(); vi.advanceTimersByTime(10_000); expect(refresh).toHaveBeenCalledTimes(2)
  })
  it('forsøger ikke uendeligt ved afvist adgang', () => {
    const off=subscribeWorkEvents(cfg,vi.fn())
    sockets[0]!.onclose!({code:1008}); vi.advanceTimersByTime(120_000)
    expect(sockets).toHaveLength(1); off()
  })
  it('deler aldrig forbindelser mellem forskellige legitimationsoplysninger', () => {
    const offA=subscribeWorkEvents(cfg,vi.fn()); const offB=subscribeWorkEvents({...cfg,authToken:'another'},vi.fn()) // noqa: literal-credential — testværdi
    expect(sockets).toHaveLength(2); offA(); offB()
  })
})
