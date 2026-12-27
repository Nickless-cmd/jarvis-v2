import { useLayoutEffect, useRef } from 'react'
import './sessionTitle.css'

// The natural width changes on a font swap even if the outer flex box does not.
export function SessionTitle({ title }: { title: string }) {
  const box = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    const row = box.current!
    const label = row.firstElementChild!
    const measure = () => {
      row.dataset.overflow = String(label.getBoundingClientRect().width > row.getBoundingClientRect().width)
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(row)
    observer.observe(label)
    return () => observer.disconnect()
  }, [title])
  return <span ref={box} className="session-titel" title={title}><span>{title}</span></span>
}
