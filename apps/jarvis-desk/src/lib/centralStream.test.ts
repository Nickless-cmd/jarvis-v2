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

  it('holder signaler adskilt under skift og tåler sen afmelding med genbrugt callback', () => {
    const next = { ...cfg, authToken: cfg.authToken + '-rotated' }
    const first = vi.fn(), shared = vi.fn(), opened = vi.fn(), dropped = vi.fn()
    const off1 = subscribeCentralStream(cfg, first, dropped)
    const off2 = subscribeCentralStream({ ...cfg }, shared)
    streams[0]!.open()
    const off3 = subscribeCentralStream(next, shared, undefined, opened)
    try {
      streams[0]!.item({ kind: 'old' } as never)
      streams[0]!.fail()
      expect(first).not.toHaveBeenCalled()
      expect(shared).not.toHaveBeenCalled()
      expect(opened).not.toHaveBeenCalled()
      expect(dropped).toHaveBeenCalledOnce()
      expect(streams[0]!.abort).toHaveBeenCalledOnce()
      off1(); off2()
      streams[1]!.open()
      streams[1]!.item({ kind: 'new' } as never)
      expect(opened).toHaveBeenCalledOnce()
      expect(shared.mock.calls).toEqual([[{ kind: 'new' }]])
      expect(first).not.toHaveBeenCalled()
      expect(streams[1]!.abort).not.toHaveBeenCalled()
    } finally { off1(); off2(); off3() }
    expect(streams[1]!.abort).toHaveBeenCalledOnce()
  })

  it('annullerer gammel genforbindelse ved skift og genåbner kun den aktuelle strøm', () => {
    vi.useFakeTimers()
    const old = vi.fn(), fresh = vi.fn()
    const a = subscribeCentralStream(cfg, old)
    const b = subscribeCentralStream(cfg, vi.fn())
    streams[0]!.fail()
    const next = { ...cfg, apiBaseUrl: 'https://other.invalid' }
    const c = subscribeCentralStream(next, fresh)
    try {
      streams[1]!.item({ kind: 'new' } as never)
      expect(old).not.toHaveBeenCalled()
      expect(fresh).toHaveBeenCalledOnce()
      vi.advanceTimersByTime(1000)
      streams[1]!.fail()
      vi.advanceTimersByTime(2000)
      expect(streams).toHaveLength(2)
      vi.advanceTimersByTime(1000)
      expect(streams).toHaveLength(3)
      expect(vi.mocked(streamCentral).mock.lastCall?.[0]).toEqual(next)
      streams[2]!.item({ kind: 'again' } as never)
      expect(fresh).toHaveBeenCalledTimes(2)
      expect(old).not.toHaveBeenCalled()
    } finally { a(); b(); c(); vi.useRealTimers() }
  })
})
