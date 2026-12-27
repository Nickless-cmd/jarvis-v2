import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import '../styles/panel-grip.css'

interface Drag {
  widthAt: (x: number) => number
  preview: (width: number) => void
  save: () => void
  restore: () => void
  close?: () => void
}

// Mål før minimumsbredden anvendes. Man skal kunne trække tilbage fra kanten.
const CLOSE_ZONE = 68

export function usePanelDrag() {
  const active = useRef<(() => void) | null>(null)
  const [dragging, setDragging] = useState('')
  const [ready, setReady] = useState(false)
  useEffect(() => () => active.current?.(), [])

  function start(e: ReactPointerEvent, id: string, drag: Drag) {
    if (active.current || e.button > 0 || e.isPrimary === false) return
    e.preventDefault()
    const { pointerId, clientX, currentTarget } = e
    currentTarget.setPointerCapture?.(pointerId)
    let moved = false
    let close = false
    setDragging(id)
    document.body.classList.add('desk-resizing-col')

    function move(event: PointerEvent) {
      if (event.pointerId !== pointerId || !Number.isFinite(event.clientX)) return
      if (!moved && Math.abs(event.clientX - clientX) < 3) return
      moved = true
      const width = drag.widthAt(event.clientX)
      close = Boolean(drag.close) && width <= CLOSE_ZONE
      setReady(close)
      drag.preview(width)
    }
    function cleanup() {
      active.current = null
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', finish)
      window.removeEventListener('pointercancel', cancel)
      window.removeEventListener('blur', abort)
      window.removeEventListener('keydown', escape, true)
      if (currentTarget.hasPointerCapture?.(pointerId)) currentTarget.releasePointerCapture(pointerId)
      document.body.classList.remove('desk-resizing-col')
      setDragging('')
      setReady(false)
    }
    function finish(event: PointerEvent) {
      if (event.pointerId !== pointerId) return
      if (event.pointerId !== undefined) move(event)
      cleanup()
      if (!moved) return
      if (close) {
        drag.restore()
        drag.close?.()
      } else drag.save()
    }
    function abort() {
      cleanup()
      if (moved) drag.restore()
    }
    function cancel(event: PointerEvent) {
      if (event.pointerId === pointerId) abort()
    }
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      event.preventDefault()
      event.stopPropagation()
      abort()
    }
    active.current = abort
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', finish)
    window.addEventListener('pointercancel', cancel)
    window.addEventListener('blur', abort)
    window.addEventListener('keydown', escape, true)
  }
  return { start, dragging, ready }
}
