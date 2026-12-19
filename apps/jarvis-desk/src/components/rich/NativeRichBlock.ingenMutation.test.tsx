// Acceptkrav 62: «render/mount/effect cannot mutate».
// Render + mount + alle effects (inkl. timere) af NativeRichBlock maa ikke
// udloese et eneste muterende kald (POST/PUT/PATCH/DELETE) — hverken via
// global fetch/sendBeacon/XHR eller via apiFetch. Laesning (GET) er tilladt.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render } from '@testing-library/react'
import {
  FladeApiContext, FladeKontrolContext, FladePraesentationContext, NativeRichBlock,
} from './NativeRichBlock'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ apiFetch }))

const config = { apiBaseUrl: 'http://x', authToken: 't' }
const MUT = /^(POST|PUT|PATCH|DELETE)$/i

const koder: Record<string, string> = {
  kontrol: JSON.stringify({ type: 'control', title: 'K', fields: [
    { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: 10 },
    { kind: 'toggle', bind: 'til', label: 'Til', value: true },
    { kind: 'select', bind: 'valg', label: 'Valg', options: ['a', 'b'], value: 'a' },
  ] }),
  tekst: JSON.stringify({ type: 'text', text: 'hej' }),
}

afterEach(() => { apiFetch.mockReset(); vi.restoreAllMocks(); vi.useRealTimers() })

describe('NativeRichBlock — render/mount/effect muterer ikke (acceptkrav 62)', () => {
  for (const [navn, kode] of Object.entries(koder)) {
    it(`${navn}: 0 muterende kald efter render, mount, rerender og timere`, async () => {
      vi.useFakeTimers()
      apiFetch.mockResolvedValue(null)
      const fetchSpy = vi.fn(async () => new Response('{}', { status: 200 }))
      vi.stubGlobal('fetch', fetchSpy)
      const beacon = vi.fn(() => true)
      Object.defineProperty(navigator, 'sendBeacon', { value: beacon, configurable: true })
      const xhrOpen = vi.spyOn(XMLHttpRequest.prototype, 'open')

      const tre = (
        <FladeApiContext.Provider value={config}>
          <FladeKontrolContext.Provider value>
            <FladePraesentationContext.Provider value={{ sessionId: 's1', beskedId: 'm1', instans: '0' }}>
              <NativeRichBlock code={kode} />
            </FladePraesentationContext.Provider>
          </FladeKontrolContext.Provider>
        </FladeApiContext.Provider>
      )
      const { rerender, unmount } = render(tre)
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
      rerender(tre)
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
      unmount()

      const apiMut = apiFetch.mock.calls.filter((c) => MUT.test(String((c[2] as { method?: string })?.method ?? 'GET')))
      const fetchMut = (fetchSpy.mock.calls as unknown[][]).filter((c) => MUT.test(String((c[1] as { method?: string })?.method ?? 'GET')))
      // Ikke-vakuum: kontrolfladen laeser reelt sin revision (GET) ved mount.
      if (navn === 'kontrol') expect(apiFetch.mock.calls.length).toBeGreaterThan(0)
      expect(apiMut).toEqual([])
      expect(fetchMut).toEqual([])
      expect(beacon).not.toHaveBeenCalled()
      expect(xhrOpen.mock.calls.filter((c) => MUT.test(String(c[0])))).toEqual([])
      vi.unstubAllGlobals()
    })
  }
})
