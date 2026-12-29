import { roundNote } from '../../lib/evidenceIdentity'
import { useMemo, useRef, useState } from 'react'
import type { RunLog } from '../../lib/answerProof'
import './testReport.css'

const ansiColor = new RegExp(String.fromCharCode(27) + '\\[[0-9;]*m', 'g')

// Link only to diagnostics actually present in this captured output.
// An exit code alone doesn't identify a failing case or even a test failure.
function failures(text: string) {
  const found: { index: number; name: string }[] = []
  for (const [index, raw] of text.split('\n').entries()) {
    const name = raw.replace(ansiColor, '').trim()
    if (/^(?:FAILED |FAIL\s+|--- FAIL: |test .+ \.\.\. FAILED$|ERROR .+::)/.test(name)) {
      found.push({ index, name })
    }
  }
  return found
}

export function TestReport({ log }: { log: RunLog }) {
  const errors = useMemo(() => failures(log.text), [log.text])
  const [selected, setSelected] = useState<number>()
  const [limit, setLimit] = useState(4)
  const target = useRef<HTMLElement>(null)
  const lines = selected == null ? [] : log.text.split('\n')
  return <div className="captured-report">
    <strong>Testlog · {log.id}{roundNote(log.round)} · exit {log.exit}</strong>
    {errors.slice(0, limit).map(({ index, name }) =>
      <button key={index} type="button" aria-pressed={selected === index} title={name}
        onClick={() => {
          setSelected(index)
          requestAnimationFrame(() => {
            target.current?.focus({ preventScroll: true })
            target.current?.scrollIntoView?.({ block: 'nearest' })
          })
        }}>
        <span>L{index + 1}</span> <span>{name}</span>
      </button>)}
    {errors.length > limit && <button type="button" onClick={() => setLimit(n => n + 12)}>
      Flere fejl · {errors.length - limit} tilbage
    </button>}
    <pre>{selected == null ? log.text : <>
      {lines.slice(0, selected).map(line => line + '\n').join('')}
      <mark tabIndex={-1} ref={target}>{lines[selected]}</mark>
      {lines.slice(selected + 1).map(line => '\n' + line).join('')}
    </>}</pre>
  </div>
}
