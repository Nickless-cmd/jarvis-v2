import { useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { Keyboard } from 'lucide-react'
import type { BrowserStream, FieldEdit, TextTarget } from '../../lib/browserStream'
import './browserKeyboard.css'

const hints = {
  selecting: 'Tjekker det valgte felt …',
  ready: 'Teksten indsættes uden at sende formularen.',
  inserting: 'Indsætter …',
  invalid: 'Vælg et almindeligt tekstfelt på siden, og åbn tastaturet igen.',
  unknown: 'Ingen bekræftelse. Tjek feltet på siden, før du prøver igen.',
}

// Keep the OS keyboard local while the server binds this edit to one focused field.
export function BrowserKeyboard({ stream, target }: {
  stream: RefObject<BrowserStream | null>
  target: TextTarget
}) {
  const fieldId = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const edit = useRef<FieldEdit | null>(null)
  const [editing, setEditing] = useState(false)
  const [status, setStatus] = useState<keyof typeof hints>('selecting')
  const [text, setText] = useState('')
  const valid = status === 'ready' && text.length > 0 && text.length <= 2000
  const { id, url, version } = target

  function dismiss() {
    dialog.current?.close?.()
    setEditing(false)
    setText('')
  }

  useLayoutEffect(() => {
    if (!editing) return
    dialog.current?.showModal?.()
    field.current?.focus()
    const connection = stream.current
    if (!connection) { setStatus('invalid'); return }
    const session = connection.selectField({ id, url, version }, reply => {
      if (reply === 'inserted') dismiss()
      else setStatus(reply)
    })
    edit.current = session
    return () => { session.close(); edit.current = null }
  }, [editing, stream, id, url, version])

  useLayoutEffect(() => {
    if (!editing || (status !== 'selecting' && status !== 'inserting')) return
    const timeout = window.setTimeout(() => {
      edit.current?.close()
      setStatus(status === 'inserting' ? 'unknown' : 'invalid')
    }, 14000)
    return () => window.clearTimeout(timeout)
  }, [editing, status])

  function insert() {
    if (!valid) return
    setStatus('inserting')
    edit.current?.insert(text)
  }

  return <>
    <button type="button" aria-label="Åbn tastatur" title="Åbn tastatur" aria-haspopup="dialog"
      onClick={() => { setStatus('selecting'); setEditing(true) }}>
      <Keyboard size={17} />
    </button>
    {editing && <dialog ref={dialog} className="browser-keyboard" aria-label="Browserens tastatur"
      onCancel={dismiss} onKeyDown={event => {
        event.stopPropagation()
        if (event.key === 'Escape' && !event.nativeEvent.isComposing) dismiss()
      }}>
      <label htmlFor={fieldId}>Tekst til det valgte felt</label>
      <p role="status">{hints[status]}</p>
      <input id={fieldId} ref={field} autoComplete="off" autoCapitalize="off" spellCheck={false} enterKeyHint="done"
        readOnly={status !== 'ready' && status !== 'selecting'}
        value={text} onChange={event => setText(event.target.value)}
        onKeyDown={event => {
          if (event.key !== 'Enter' || event.nativeEvent.isComposing) return
          event.preventDefault()
          insert()
        }} />
      {text.length > 2000 && <p role="alert">Brug højst 2.000 tegn.</p>}
      <div>
        <button type="button" onClick={dismiss}>{status === 'ready' || status === 'selecting' ? 'Annullér' : 'Luk'}</button>
        <button type="button" disabled={!valid} onClick={insert}>Indsæt</button>
      </div>
    </dialog>}
  </>
}
