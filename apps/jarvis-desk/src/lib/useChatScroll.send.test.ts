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
