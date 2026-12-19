import { beforeEach, describe, expect, it, vi } from 'vitest'
import { subscribeCentralStream } from './centralStream'
import { streamCentral } from './api'
vi.mock('./api', () => ({ streamCentral: vi.fn() }))
const cfg = { apiBaseUrl: 'http://example', authToken: 'token' }
const streams: { fail: () => void; open: () => void; item: (event: never) => void; abort: ReturnType<typeof vi.fn> }[] = []
beforeEach(() => {
  streams.length = 0
  vi.mocked(streamCentral).mockImplementation((_cfg, item, fail, open) => {
    const stream = { fail: fail!, open: open!, item, abort: vi.fn() }; streams.push(stream); return stream
  })
})
describe('Centralens delte strøm', () => {
  it('melder faktisk forbindelse til alle abonnenter, også dem der tilsluttes senere', () => {
    const connected=vi.fn(); const off=subscribeCentralStream(cfg,vi.fn(),undefined,connected)
    expect(connected).not.toHaveBeenCalled(); streams[0]!.open(); expect(connected).toHaveBeenCalledOnce()
    const late=vi.fn(); const off2=subscribeCentralStream(cfg,vi.fn(),undefined,late)
    expect(late).toHaveBeenCalledOnce(); off(); off2()
  })
  it('en forsinket afslutning af en gammel strøm må ikke afbryde den nye', () => {
    const oldOff = subscribeCentralStream(cfg, vi.fn()); oldOff()
    const next = vi.fn(); const newOff = subscribeCentralStream(cfg, next)
    expect(streams).toHaveLength(2)
    streams[0]!.fail()
    const third = vi.fn(); const thirdOff = subscribeCentralStream(cfg, third)
    expect(streams).toHaveLength(2)
    streams[1]!.item({kind:'error'} as never)
    expect(next).toHaveBeenCalledOnce(); expect(third).toHaveBeenCalledOnce()
    newOff(); thirdOff()
  })
})
