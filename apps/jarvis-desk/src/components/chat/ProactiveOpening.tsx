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
    if (!base || !state.presence_enabled) return
    let live = true
    let pending = false
    const editing = () => {
      const active = document.activeElement
      return active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement || (active instanceof HTMLElement && active.isContentEditable)
    }
    const check = () => {
      if (document.visibilityState === 'hidden') { setOpening(null); return }
      if (pending || editing()) return
      pending = true
      void apiFetch<Opening>({ apiBaseUrl: base, authToken: token ?? null }, '/presence/opening', {
        method: 'POST', body: { busy: false, composing: false }, retries: 0,
      }).then(value => {
        if (live && !editing() && document.visibilityState !== 'hidden' && value.shown) setOpening(value)
      }).catch(() => undefined).finally(() => { pending = false })
    }
    check()
    document.addEventListener('visibilitychange', check)
    window.addEventListener('focus', check)
    return () => {
      live = false
      document.removeEventListener('visibilitychange', check)
      window.removeEventListener('focus', check)
    }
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
