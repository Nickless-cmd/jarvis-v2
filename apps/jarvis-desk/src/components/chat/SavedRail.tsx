import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { Bookmark, Pin, PinOff } from 'lucide-react'
import type { RailAnchor } from './MessageRail'
import './savedRail.css'

export function SavedRail({ anchors, active, jump, togglePin }: {
  anchors: RailAnchor[]
  active: string | null
  jump: (id: string) => void
  togglePin: (id: string) => void
}) {
  const root = useRef<HTMLElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const timer = useRef<number | undefined>(undefined)
  const [state, setState] = useState<'closed' | 'peek' | 'held'>('closed')
  const [pins, setPins] = useState(false)
  const id = useId()
  const open = state !== 'closed'
  const count = Math.min(5, anchors.length)
  // Et kompakteringspunkt og det følgende kapitel kan dele samme mål.
  const current = anchors.find(a => a.id === active && a.slags !== 'komprimering')
    ?? anchors.find(a => a.id === active) ?? anchors[0]
  const index = current ? anchors.indexOf(current) : 0
  const tick = Math.round(index * (count - 1) / Math.max(1, anchors.length - 1))
  const saved = anchors.filter(a => a.slags === 'fastgjort')
  const cancel = useCallback(() => window.clearTimeout(timer.current), [])
  const close = useCallback(() => { cancel(); setState('closed') }, [cancel])
  useEffect(() => {
    const outside = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) close() }
    const escape = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      close()
      if (root.current?.contains(document.activeElement)) trigger.current?.focus({ preventScroll: true })
    }
    if (open) {
      document.addEventListener('pointerdown', outside, true)
      document.addEventListener('keydown', escape, true)
    }
    return () => {
      cancel()
      document.removeEventListener('pointerdown', outside, true)
      document.removeEventListener('keydown', escape, true)
    }
  }, [open, cancel, close])
  useLayoutEffect(() => {
    // Only the list can move when hovering, never a transcript ancestor.
    const box = list.current
    const row = box?.querySelector<HTMLElement>('[aria-current=true]')
    if (box && row) box.scrollTop = Math.max(0, row.offsetTop - box.clientHeight / 2)
  }, [open, pins])
  return <nav ref={root} aria-label="Spring til besked" className="saved-rail"
    onMouseEnter={() => {
      cancel()
      if (!open) timer.current = window.setTimeout(() => setState('peek'), 220)
    }}
    onMouseLeave={() => {
      cancel()
      if (state === 'peek') timer.current = window.setTimeout(close, 240)
    }}
    onBlur={e => { if (e.relatedTarget instanceof Node && !e.currentTarget.contains(e.relatedTarget)) close() }}>
    <button ref={trigger} type="button" className="saved-trigger" aria-expanded={open} aria-controls={open ? id : undefined}
      aria-label="Find i samtalen" title="Find i samtalen" onClick={() => {
        cancel()
        setState(state === 'held' ? 'closed' : 'held')
      }}>
      <Bookmark size={13} aria-hidden />
      {Array.from({ length: count }, (_, n) => <i key={n} aria-hidden className={n === tick ? 'here' : ''} />)}
    </button>
    {open && <div id={id} className="saved-pop" onFocus={() => { cancel(); setState('held') }}>
      <div className="saved-cap">I samtalen · {anchors.length} {anchors.length === 1 ? 'sted' : 'steder'}
        <button type="button" aria-pressed={pins} onClick={() => setPins(v => !v)}><Pin size={13} /> Fastgjorte {saved.length}</button>
      </div>
      <div ref={list} className="saved-list">
        {pins && !saved.length && <p>Ingen fastgjorte beskeder</p>}
        {(pins ? saved : anchors).map(a => {
          const pinned = a.slags === 'fastgjort'
          const label = pinned ? 'Frigør' : 'Fastgør'
          return <div key={(a.slags === 'komprimering' ? 'compact:' : 'message:') + a.id} className="saved-item">
            <button type="button" aria-current={a === current || undefined} title={a.label}
              onClick={() => { close(); trigger.current?.focus({ preventScroll: true }); jump(a.id) }}>
              <span>{a.label}</span>
              {a.svar && <small>{a.svar}</small>}
              {a.fejl && <small>Turen endte i en fejl</small>}
            </button>
            {a.slags !== 'komprimering' && <button type="button" title={label} aria-label={label + ' ' + a.label}
              onClick={() => {
                if (pins && pinned) trigger.current?.focus({ preventScroll: true })
                togglePin(a.id)
              }}>{pinned ? <PinOff size={14} /> : <Pin size={14} />}</button>}
          </div>
        })}
      </div>
    </div>}
  </nav>
}
