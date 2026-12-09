import { useEffect, useState } from 'react'
import { apiFetch, type ApiConfig } from '../../lib/api'
import { useChatFlow } from '../../hooks/useChatFlow'

type Opening = { shown: boolean; greeting?: string; pending?: number | null; observed_at?: string }
/** Explicit home surface; it never inserts a synthetic assistant message. */
export function ProactiveOpening({ config }: { config?: ApiConfig }) {
  const { state } = useChatFlow()
  const [opening, setOpening] = useState<Opening | null>(null)
  const base = config?.apiBaseUrl
  const token = config?.authToken
  useEffect(() => {
    setOpening(null)
    if (!base || !state.presence_enabled || document.visibilityState === 'hidden') return
    const active = document.activeElement
    if (active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement || (active instanceof HTMLElement && active.isContentEditable)) return
    let live = true
    void apiFetch<Opening>({ apiBaseUrl: base, authToken: token ?? null }, '/presence/opening', {
      method: 'POST', body: { busy: false, composing: false }, retries: 0,
    }).then(value => {
      const focused = document.activeElement
      const editing = focused instanceof HTMLInputElement || focused instanceof HTMLTextAreaElement || (focused instanceof HTMLElement && focused.isContentEditable)
      if (live && !editing && document.visibilityState !== 'hidden') setOpening(value)
    }).catch(() => undefined)
    return () => { live = false }
  }, [base, token, state.presence_enabled])
  if (!state.presence_enabled || !opening?.shown) return null
  return <aside className="greeting-hint" aria-label="Ved tilbagekomst">
    <span><strong>{opening.greeting}.</strong>{' '}
      {opening.pending == null ? 'Jeg kunne ikke hente dine ventende notifikationer.' : opening.pending > 0 ? `${opening.pending} notifikationer venter på dig.` : 'Ingen ventende notifikationer i dit overblik.'}
      {opening.observed_at && <small> Status fra {new Date(opening.observed_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}.</small>}
    </span>
    <button type="button" aria-label="Skjul velkomst" onClick={() => setOpening(null)}>×</button>
  </aside>
}
