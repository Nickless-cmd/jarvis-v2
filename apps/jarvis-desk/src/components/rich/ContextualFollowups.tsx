import './contextualFollowups.css'
import { useEffect, useRef, useState } from 'react'
import { apiFetch, type ApiConfig } from '../../lib/api'

interface Choices { id?: string; message_id?: string; suggestions: string[] }

/** Model-authored metadata, shown only at the completed conversation boundary. */
export function ContextualFollowups({ config, sessionId, busy, enabled, onSend, messageId }: {
  messageId?: string
  config?: ApiConfig; sessionId?: string | null; busy: boolean; enabled: boolean
  onSend: (text: string) => void
}) {
  const [choices, setChoices] = useState<Choices>({ suggestions: [] })
  const [editing, setEditing] = useState<number | null>(null)
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const sending = useRef(false)
  const generation = useRef(0)
  const current = useRef({ sessionId, busy, enabled })
  current.current = { sessionId, busy, enabled }
  const base = config?.apiBaseUrl
  const token = config?.authToken
  useEffect(() => {
    const epoch = ++generation.current
    setChoices({ suggestions: [] }); setEditing(null); setPending(false); setError('')
    sending.current = false
    if (!base || !sessionId || busy || !enabled) return
    void apiFetch<Choices>({ apiBaseUrl: base, authToken: token ?? null },
      `/composer/sessions/${encodeURIComponent(sessionId)}/followups`).then(value => {
      if (generation.current === epoch) setChoices(value)
    }).catch(() => undefined)
    return () => { generation.current++ }
  }, [base, token, sessionId, busy, enabled, messageId])
  const send = async (index: number, edited?: string) => {
    if (!config || !sessionId || !choices.id || busy || !enabled || sending.current) return
    if (edited?.trim().startsWith('/')) { setError('Skriv en almindelig besked uden skråstregskommando.'); return }
    const epoch = generation.current
    sending.current = true; setPending(true); setError('')
    try {
      const result = await apiFetch<{ status: string; text?: string }>(config,
        `/composer/sessions/${encodeURIComponent(sessionId)}/followups/claim`, {
          method: 'POST', body: { suggestion_id: choices.id, index }, retries: 0,
        })
      if (epoch !== generation.current || current.current.sessionId !== sessionId || current.current.busy || !current.current.enabled) return
      if (result.status !== 'ok' || !result.text) { setChoices({ suggestions: [] }); return }
      const text = (edited ?? result.text).trim()
      setChoices({ suggestions: [] })
      if (text) onSend(text)
    } catch { if (epoch === generation.current) setError('Kunne ikke hente forslaget. Prøv igen.') }
    finally { if (epoch === generation.current) { sending.current = false; setPending(false) } }
  }
  if (!enabled || busy || !choices.suggestions.length) return null
  return <section className="contextual-followups" aria-label="Forslag til næste besked" aria-busy={pending}>
    {choices.suggestions.map((text, index) => <span key={index}>
      <button type="button" disabled={pending} onClick={() => void send(index)}>{text}</button>
      <button type="button" disabled={pending} aria-label={`Rediger forslag: ${text}`} onClick={() => { setEditing(index); setDraft(text) }}>Rediger</button>
    </span>)}
    {editing !== null && <form onSubmit={event => { event.preventDefault(); void send(editing, draft) }}>
      <label>Din besked<input autoFocus maxLength={1000} value={draft} onChange={event => setDraft(event.target.value)} /></label>
      <button type="submit" disabled={pending || !draft.trim()}>Send</button>
      <button type="button" onClick={() => setEditing(null)}>Annuller</button>
    </form>}
    {error && <span role="alert">{error}</span>}
  </section>
}
