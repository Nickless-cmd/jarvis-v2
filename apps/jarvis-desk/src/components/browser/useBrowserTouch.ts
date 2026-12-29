import { useLayoutEffect, useRef, type PointerEvent, type RefObject } from 'react'
import { tilSideKoord, type BrowserStream } from '../../lib/browserStream'

type Touch = PointerEvent<HTMLCanvasElement>
interface Gesture {
  id: number
  stream: BrowserStream
  context: symbol
  startX: number
  startY: number
  x: number
  y: number
  dx: number
  dy: number
  scrolling: boolean
  frame?: number
}

// The PWA shows a remote page on a canvas. Deciding on lift keeps a
// touch-scroll from pressing a link on the page before the finger moves.
export function useBrowserTouch(
  stream: RefObject<BrowserStream | null>,
  size: RefObject<{ w: number; h: number }>,
  version: string | undefined, tab: number | undefined, url: string | undefined,
) {
  const gesture = useRef<Gesture | null>(null)
  function cancel() {
    const g = gesture.current
    if (g?.frame !== undefined) cancelAnimationFrame(g.frame)
    gesture.current = null
  }
  useLayoutEffect(() => cancel, [version, tab, url])

  function start(e: Touch) {
    if (e.pointerType !== 'touch' || !version || !stream.current) return
    // Suppress browser-generated compatibility mouse events for our taps.
    e.preventDefault()
    cancel()
    if (!e.isPrimary) return
    const context = stream.current.touchContext(version, tab, url)
    if (!context) return
    const el = e.currentTarget
    const rect = el.getBoundingClientRect()
    if (!rect.width || !rect.height) return
    if (!el.hasPointerCapture?.(e.pointerId)) el.setPointerCapture(e.pointerId)
    const { w, h } = size.current
    const { x, y } = tilSideKoord(e.clientX, e.clientY, rect, w, h)
    gesture.current = {
      id: e.pointerId, stream: stream.current, context,
      startX: e.clientX, startY: e.clientY, x, y, dx: 0, dy: 0, scrolling: false,
    }
  }

  function current(g: Gesture) {
    return g.stream === stream.current && version && g.stream.touchContext(version, tab, url) === g.context
  }

  function flush(g: Gesture) {
    g.frame = undefined
    if (gesture.current !== g || !current(g) || (!g.dx && !g.dy)) return
    g.stream.send({ t: 'mouse', kind: 'wheel', x: g.x, y: g.y, dx: g.dx, dy: g.dy })
    g.dx = g.dy = 0
  }

  function track(e: Touch, end: boolean) {
    const g = gesture.current
    if (!g || g.id !== e.pointerId) return
    if (!current(g)) return cancel()
    const dx = g.startX - e.clientX, dy = g.startY - e.clientY
    if (g.scrolling || Math.hypot(dx, dy) >= 8) {
      g.scrolling = true
      g.dx += dx
      g.dy += dy
      g.startX = e.clientX
      g.startY = e.clientY
      if (!end && g.frame === undefined) g.frame = requestAnimationFrame(() => flush(g))
    }
    if (!end) return
    if (g.frame !== undefined) cancelAnimationFrame(g.frame)
    if (g.scrolling) {
      flush(g)
    } else {
      e.currentTarget.focus({ preventScroll: true })
      const point = { t: 'mouse', x: g.x, y: g.y, button: 'left' } as const
      g.stream.send({ ...point, kind: 'down' })
      g.stream.send({ ...point, kind: 'up' })
    }
    gesture.current = null
  }
  function abort(e: Touch) {
    if (gesture.current?.id === e.pointerId) cancel()
  }

  return {
    onPointerDown: start,
    onPointerMove: (e: Touch) => track(e, false),
    onPointerUp: (e: Touch) => track(e, true),
    onPointerCancel: abort,
    onLostPointerCapture: abort,
  }
}
