import { useEffect, useState, type ReactNode } from 'react'
import { useSettings } from '../../hooks/useSettings'
import type { ApiConfig } from '../../lib/api'
import {
  anmodOmBrowserAdgang,
  hentBrowserAnmodningStatus,
  hentEnheder,
} from '../../lib/enheder'

const REQUEST_KEY = 'jarvis-desk:browser-code-request'

type Phase = 'checking' | 'pending' | 'denied' | 'expired' | 'error' | 'allowed'

function browserName(): string {
  const platform = String(navigator.platform || 'denne enhed').trim()
  return `Browser på ${platform}`
}

export function BrowserCodeGate({ config, children }: { config: ApiConfig; children: ReactNode }) {
  const { update } = useSettings()
  const [phase, setPhase] = useState<Phase>('checking')
  const [requestId, setRequestId] = useState('')
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  const [checked, setChecked] = useState<ApiConfig | null>(null)
  const current = checked?.apiBaseUrl === config.apiBaseUrl && checked?.authToken === config.authToken
  const { apiBaseUrl, authToken } = config

  useEffect(() => {
    let alive = true
    const client = { apiBaseUrl, authToken }
    setChecked(null)
    setPhase('checking')
    setRequestId('')
    setError('')
    const check = async () => {
      const overview = await hentEnheder(client)
      if (!alive) return
      if (!overview.ok) { setPhase('error'); setError(overview.fejl); return }
      setChecked(client)
      if (!overview.data.kraev_aktivt || overview.data.denne.kode_tilladt) {
        try { localStorage.removeItem(REQUEST_KEY) } catch { /* optional storage */ }
        setPhase('allowed')
        return
      }
      let id = ''
      try { id = localStorage.getItem(REQUEST_KEY) || '' } catch { /* optional storage */ }
      if (!id) {
        const created = await anmodOmBrowserAdgang(client, browserName())
        if (!alive) return
        if (!created.ok) { setPhase('error'); setError(created.fejl); return }
        id = String(created.data.request_id || '')
        if (!id) { setPhase('error'); return }
        try { localStorage.setItem(REQUEST_KEY, id) } catch { /* still poll while mounted */ }
      }
      setRequestId(id)
      setPhase('pending')
    }
    void check()
    return () => { alive = false }
  }, [apiBaseUrl, authToken, attempt])

  useEffect(() => {
    if (!current || !requestId || phase !== 'pending') return
    let alive = true
    let polling = false
    const poll = async () => {
      if (polling) return
      polling = true
      const result = await hentBrowserAnmodningStatus(config, requestId)
      if (!alive) return
      if (!result.ok) { setPhase('error'); setError(result.fejl); return }
      const state = result.data.state
      if (state === 'pending') polling = false
      if (state === 'approved' && result.data.token) {
        try { localStorage.removeItem(REQUEST_KEY) } catch { /* harmless */ }
        try { await update({ authToken: result.data.token }) }
        catch { if (alive) setPhase('error'); return }
        if (alive) setPhase('allowed')
      } else if (state === 'denied' || state === 'expired') {
        try { localStorage.removeItem(REQUEST_KEY) } catch { /* harmless */ }
        setRequestId('')
        setPhase(state)
      } else if (state !== 'pending') {
        setPhase('error')
      }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 2000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [config, current, phase, requestId, update])

  if (current && phase === 'allowed') return <>{children}</>
  return (
    <section className="browser-code-gate" role="status" aria-live="polite">
      <div className="browser-code-gate-card">
        <h2>Godkend denne browser i Jarvis Desk</h2>
        {phase === 'checking' ? <p>Kontrollerer denne browser…</p> : null}
        {phase === 'pending' ? (
          <p>Anmodningen er sendt. Åbn Jarvis Desk på din betroede computer og vælg <strong>Godkend</strong>. Denne side åbner automatisk bagefter.</p>
        ) : null}
        {phase === 'denied' ? <p>Jarvis Desk afviste anmodningen.</p> : null}
        {phase === 'expired' ? <p>Anmodningen udløb, før den blev godkendt.</p> : null}
        {phase === 'error' ? <p className="enheder-fejl">{error || 'Godkendelsen kunne ikke gennemføres.'}</p> : null}
        {(phase === 'denied' || phase === 'expired' || phase === 'error') ? (
          <button type="button" className="account-google-btn" onClick={() => {
            try { localStorage.removeItem(REQUEST_KEY) } catch { /* harmless */ }
            setRequestId(''); retry(n => n + 1)
          }}>Send ny anmodning</button>
        ) : null}
        <p className="account-google-hint">Der bruges ingen TOTP-kode. Godkendelsen kommer fra den Desk-installation, der allerede er tilføjet.</p>
      </div>
    </section>
  )
}
