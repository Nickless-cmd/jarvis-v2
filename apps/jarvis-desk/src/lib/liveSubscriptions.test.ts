import { afterEach, describe, expect, it, vi } from 'vitest'
import * as desk from './widgetLive'
import * as mobile from '../../../mobile/src/lib/widgetLive'
import * as deskReg from './liveSubscriptions'
import * as mobileReg from '../../../mobile/src/lib/liveSubscriptions'

for (const [name, client, reg] of [['Desk', desk, deskReg], ['mobile', mobile, mobileReg]] as const) {
  describe(`${name}: logout stopper abonnementer`, () => {
    afterEach(() => { reg.stopAllLiveSubscriptions(); vi.unstubAllGlobals() })

    it('stopAllLiveSubscriptions aborterer fetch-signalet for alle aktive streams og tømmer registret', async () => {
      const signals: AbortSignal[] = []
      vi.stubGlobal('fetch', vi.fn((_u: string, init: RequestInit) => {
        signals.push(init.signal as AbortSignal)
        return new Promise<Response>(() => {})
      }))
      client.streamWidgetLive({ apiBaseUrl: 'https://api.test', authToken: 't' }, 'a', 'i1', () => {})
      client.streamWidgetLive({ apiBaseUrl: 'https://api.test', authToken: 't' }, 'b', 'i2', () => {})
      await new Promise(r => setTimeout(r, 0))
      expect(reg.activeLiveSubscriptionCount()).toBe(2)
      expect(signals).toHaveLength(2)
      expect(signals.every(s => !s.aborted)).toBe(true)

      expect(reg.stopAllLiveSubscriptions()).toBe(2)
      expect(signals.every(s => s.aborted)).toBe(true)
      expect(reg.activeLiveSubscriptionCount()).toBe(0)
    })

    it('manuel abort afmelder, og logout efter det rører ikke noget', async () => {
      vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
      const s = client.streamWidgetLive({ apiBaseUrl: 'https://api.test', authToken: 't' }, 'a', 'i1', () => {})
      s.abort()
      expect(reg.activeLiveSubscriptionCount()).toBe(0)
      expect(reg.stopAllLiveSubscriptions()).toBe(0)
    })

    it('efter logout lukkes en allerede åben body og ingen ramme leveres', async () => {
      const cancel = vi.fn(() => Promise.resolve())
      let release!: (v: { done: boolean; value?: Uint8Array }) => void
      const read = vi.fn(() => new Promise<{ done: boolean; value?: Uint8Array }>(r => { release = r }))
      vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, headers: new Headers(), body: { getReader: () => ({ read, releaseLock() {} }), cancel } })))
      const frames: unknown[] = []
      client.streamWidgetLive({ apiBaseUrl: 'https://api.test', authToken: 't' }, 'a', 'i1', r => frames.push(r))
      for (let i = 0; i < 10 && !read.mock.calls.length; i++) await new Promise(r => setTimeout(r, 0))
      reg.stopAllLiveSubscriptions()
      release({ done: false, value: new TextEncoder().encode('data: {"kilde":"a","instans":"i1","epoch":"e","revision":1,"data":{}}\n\n') })
      await new Promise(r => setTimeout(r, 5))
      expect(frames).toEqual([])
    })
  })
}
