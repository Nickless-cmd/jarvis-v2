import { roundNote } from '../../lib/evidenceIdentity'
import { useLayoutEffect, useRef } from 'react'
import type { InspectorTarget } from '../../lib/inspectorTargets'
import './recordedFile.css'

export function RecordedFileInspector({ target, onBack }: {
  target: Extract<InspectorTarget, { type: 'recorded-file' }>
  onBack: () => void
}) {
  const { location, excerpt } = target
  const body = useRef<HTMLDivElement>(null)
  const selected = useRef<HTMLDivElement>(null)
  const last = excerpt.first + excerpt.lines.length - 1
  const available = !!location.message && !!location.call && !!location.run &&
    location.path === excerpt.path && location.revision === excerpt.revision &&
    Number.isSafeInteger(location.line) && location.line >= excerpt.first && location.line <= last
  useLayoutEffect(() => {
    const box = body.current, row = selected.current
    if (!box || !row) return
    row.focus({ preventScroll: true })
    box.scrollTop = Math.max(0, row.offsetTop - (box.clientHeight - row.offsetHeight) / 2)
  }, [target])
  if (!available) return <div role="alert" className="inspector-body">
    Linjen findes ikke i denne læsning. <button type="button" onClick={onBack}>Tilbage til kilden</button>
  </div>
  return <section className="inspector-body recorded-file" aria-label="Gemt filudsnit" onKeyDown={e => {
    if (e.key === 'Escape') { e.stopPropagation(); onBack() }
  }}>
    <strong>{location.path}</strong>
    <p>L{excerpt.first}–{last} · {excerpt.clipped ? 'Afkortet læsning' : 'Gemt læsning'}</p>
    <small>{excerpt.revision ? 'Git-revision ' + excerpt.revision : 'Git-revision ikke oplyst'}</small>
    <small>Tur {location.run} · besked {location.message} · kald {location.call}{roundNote(location.round)}</small>
    <div className="recorded-lines" ref={body}>
      {excerpt.lines.map((value, i) => {
        const number = excerpt.first + i
        const current = number === location.line
        return <div key={number} ref={current ? selected : undefined} tabIndex={current ? -1 : undefined}
          aria-current={current || undefined}><span>{number}</span><code>{value}</code></div>
      })}
    </div>
  </section>
}
