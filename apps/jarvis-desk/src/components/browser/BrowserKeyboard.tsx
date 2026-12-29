import { useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { Keyboard } from 'lucide-react'
import type { BrowserStream, TextTarget } from '../../lib/browserStream'
import './browserKeyboard.css'

// A remote field only has pixels on the PWA canvas. Let the OS edit a
// local value and insert it once, without simulating Enter on the site.
export function BrowserKeyboard({ stream, target }: {
  stream: RefObject<BrowserStream | null>
  target: TextTarget
}) {
  const fieldId = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const valid = text.length > 0 && text.length <= 2000

  useLayoutEffect(() => {
    if (!editing) return
    dialog.current?.showModal?.()
    field.current?.focus()
  }, [editing])

  function dismiss() {
    dialog.current?.close?.()
    setEditing(false)
    setText('')
  }

  function insert() {
    if (!valid) return
    stream.current?.send({ t: 'text', text }, target)
    dismiss()
  }

  return <>
    <button type="button" aria-label="Åbn tastatur" title="Åbn tastatur" aria-haspopup="dialog"
      onClick={() => setEditing(true)}>
      <Keyboard size={17} />
    </button>
    {editing && <dialog ref={dialog} className="browser-keyboard" aria-label="Browserens tastatur"
      onCancel={dismiss} onKeyDown={event => {
        event.stopPropagation()
        if (event.key === 'Escape' && !event.nativeEvent.isComposing) dismiss()
      }}>
      <label htmlFor={fieldId}>Tekst til det valgte felt</label>
      <p>Vælg først et felt på siden. Brug ikke dette til adgangskoder.</p>
      <input id={fieldId} ref={field} autoComplete="off" autoCapitalize="off" spellCheck={false} enterKeyHint="done"
        value={text} onChange={event => setText(event.target.value)}
        onKeyDown={event => {
          if (event.key !== 'Enter' || event.nativeEvent.isComposing) return
          event.preventDefault()
          insert()
        }} />
      {text.length > 2000 && <p role="alert">Brug højst 2.000 tegn.</p>}
      <div>
        <button type="button" onClick={dismiss}>Annullér</button>
        <button type="button" disabled={!valid} onClick={insert}>Indsæt</button>
      </div>
    </dialog>}
  </>
}
