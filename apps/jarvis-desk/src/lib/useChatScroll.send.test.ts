import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { useChatScroll } from './useChatScroll'

afterEach(() => vi.unstubAllGlobals())

it('reserves one viewport only on local send, consumes the gap and respects reading across wakeups', () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  const el = document.createElement('div')
  el.innerHTML = '<div data-user-row data-rail-id="u-1"></div><div class="bund-anker"></div>'
  const row = el.firstElementChild as HTMLElement
  const end = el.lastElementChild as HTMLElement
  const used = () => parseFloat(end.style.getPropertyValue('--sent-used')) || 400
  const tail = () => Math.max(1, 400 - used())
  let body = 120
  let top = 0
  const rect = (y: number) => ({ top: y, height: 45 }) as DOMRect
  row.getBoundingClientRect = () => rect(500 - top)
  end.getBoundingClientRect = () => rect(500 + body - top)
  Object.defineProperties(el, {
    clientHeight: { value: 400 },
    scrollHeight: { get: () => 500 + body + tail() },
    scrollTop: { get: () => top, set: (y: number) => { top = Math.min(el.scrollHeight - 400, y) } },
  })
  const ref = { current: el }
  const hook = renderHook(({ session, active }) => useChatScroll(ref, {
    session, arbejder: active, aktiv: active, glid: true,
  }), { initialProps: { session: 's', active: false } })
  expect(tail()).toBe(1)
  hook.result.current.sent('s', 'u-1')
  hook.rerender({ session: 's', active: true })
  expect(top).toBe(484)
  expect(tail()).toBe(264)
  row.dataset.railId = 'server-id'
  body += 200
  act(() => hook.result.current.melder('ny-besked'))
  expect(tail()).toBe(64)
  expect(top).toBe(484)
  body += 200
  act(() => hook.result.current.melder('resize'))
  expect(tail()).toBe(1)
  expect(top).toBe(621)
  el.scrollTop = 300
  act(() => hook.result.current.onScroll())
  hook.rerender({ session: 's', active: false })
  hook.rerender({ session: 's', active: true })
  expect(top).toBe(300)
  body = 90
  act(() => hook.result.current.onScroll())
  expect(tail()).toBe(294)
  hook.rerender({session: 'other', active: false})
  expect(tail()).toBe(1)
  hook.unmount()
})

it('ignores a queued scroll from composer collapse on local send but lets a new gesture interrupt the glide', () => {
  const frames = new Map<number, FrameRequestCallback>()
  let seq = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => { frames.set(++seq, cb); return seq })
  vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id))
  const tick = (time: number) => act(() => {
    const current = [...frames.values()]
    frames.clear()
    current.forEach(cb => cb(time))
  })
  const el = document.createElement('div')
  el.innerHTML = '<div data-user-row data-rail-id="msg"></div><div class="bund-anker"></div>'
  let floor = 930
  let top = floor
  Object.defineProperties(el, {
    clientHeight: { get: () => 600 },
    scrollHeight: { get: () => floor + 600 },
    scrollTop: { get: () => top, set: (y: number) => { top = Math.min(floor, y) } },
  })
  const ref = { current: el }
  const hook = renderHook(() => useChatScroll(ref, { session: 's', arbejder: false, aktiv: false, glid: true }))
  act(() => hook.result.current.containerRef(el))
  // The keyboard closes before the next layout. The browser has clamped
  // scrollTop, but dispatches that scroll only AFTER the local row mounts.
  top = 835
  floor = 1410
  hook.result.current.sent('s', 'msg')
  hook.rerender()
  const scroll = () => act(() => {
    hook.result.current.onScroll()
    el.dispatchEvent(new Event('scrollend'))
  })
  scroll()
  tick(0)
  tick(80)
  expect(top).toBeGreaterThan(835)
  expect(top).toBeLessThan(floor)
  expect(hook.result.current.atBottom).toBe(true)
  top -= 80
  const reading = top
  scroll()
  tick(600)
  expect(top).toBe(reading)
  expect(hook.result.current.atBottom).toBe(false)
  hook.unmount()
})
