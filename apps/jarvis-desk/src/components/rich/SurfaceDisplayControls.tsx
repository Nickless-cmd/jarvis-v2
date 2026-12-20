import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { Maximize2, Minimize2, PictureInPicture2 } from 'lucide-react'
import './surfaceDisplayControls.css'

export type SurfaceDisplayMode = 'inline' | 'pip' | 'fuldskaerm'

/** A completed local tap reveals controls; scrolling and cancellation do not. */
export function useSurfaceControlsReveal() {
  const [touchVisible, setTouchVisible] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const gesture = useRef<{ id: number; x: number; y: number; moved: boolean } | null>(null)
  const root = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    const outside = (event: globalThis.PointerEvent) => {
      if (event.pointerType === 'touch' && root.current && !root.current.contains(event.target as Node)) setTouchVisible(false)
    }
    document.addEventListener('pointerdown', outside, true)
    return () => { if (timer.current) clearTimeout(timer.current); document.removeEventListener('pointerdown', outside, true) }
  }, [])
  const touchHandlers = {
    onPointerDownCapture: (event: PointerEvent<HTMLDivElement>) => {
      if (event.pointerType !== 'touch') return
      root.current = event.currentTarget
      gesture.current = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: false }
    },
    onPointerMoveCapture: (event: PointerEvent<HTMLDivElement>) => {
      const tap = gesture.current
      if (tap?.id === event.pointerId && Math.hypot(event.clientX - tap.x, event.clientY - tap.y) > 10) tap.moved = true
    },
    onPointerCancelCapture: () => { gesture.current = null },
    onPointerUpCapture: (event: PointerEvent<HTMLDivElement>) => {
      const tap = gesture.current; gesture.current = null
      if (!tap || tap.id !== event.pointerId || tap.moved) return
      setTouchVisible(true)
      if (timer.current) clearTimeout(timer.current)
      timer.current = setTimeout(() => setTouchVisible(false), 2600)
    },
  }
  return { touchVisible, touchHandlers }
}

export function SurfaceDisplayControls({ mode, onChange }: {
  mode: SurfaceDisplayMode
  onChange: (mode: SurfaceDisplayMode) => void
}) {
  const pip = mode === 'pip'
  const full = mode === 'fuldskaerm'
  return <div className="surface-display-controls" role="group" aria-label="Visningstilstand">
    <button type="button" className="msg-action-btn" aria-label={pip ? 'Luk pip' : 'Pip'} title={pip ? 'Luk pip' : 'Pip'}
      aria-pressed={pip} onClick={() => onChange(pip ? 'inline' : 'pip')}><PictureInPicture2 size={13} aria-hidden="true" /></button>
    <button type="button" className="msg-action-btn" aria-label={full ? 'Luk fuldskærm' : 'Fuldskærm'} title={full ? 'Luk fuldskærm' : 'Fuldskærm'}
      aria-pressed={full} onClick={() => onChange(full ? 'inline' : 'fuldskaerm')}>
      {full ? <Minimize2 size={13} aria-hidden="true" /> : <Maximize2 size={13} aria-hidden="true" />}
    </button>
  </div>
}
