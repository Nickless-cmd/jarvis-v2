import { useEffect, useRef, useState } from 'react'
import { apiFetch, type ApiConfig } from '../../lib/api'

type State = 'checking' | 'ready' | 'submitting' | 'delivered' | 'past' | 'denied' | 'unavailable' | 'unknown'
type Surface = { approval_id?: unknown; revision?: unknown; name?: unknown; action?: unknown; status?: unknown; current_paused?: unknown }

export function RoutinePauseApproval({ config, approvalId, revision, name }: {
  config?: ApiConfig; approvalId: string; revision: 1; name: string
}) {
  const [state, setState] = useState<State>('checking')
  const [confirmedName, setConfirmedName] = useState('')
  const decisionStarted = useRef(false)
  const decisionInFlight = useRef(false)
  const generation = useRef(0)

  useEffect(() => {
    let active = true
    let sequence = 0
    generation.current += 1
    decisionStarted.current = false
    decisionInFlight.current = false
    setState('checking')
    setConfirmedName('')
    if (!config?.authToken) { setState('unavailable'); return }
    const revalidate = async () => {
      const request = ++sequence
      const requestGeneration = generation.current
      try {
        const surface = await apiFetch<Surface>(config, `/chat/routine-pause-approvals/${encodeURIComponent(approvalId)}`, { retries: 0, cache: 'no-store' })
        if (!active || decisionInFlight.current || request !== sequence || requestGeneration !== generation.current) return
        if (surface.approval_id !== approvalId || surface.revision !== revision || surface.action !== 'pause' || surface.name !== name) throw new Error('mismatch')
        setConfirmedName(name)
        if (surface.status === 'delivered' && typeof surface.current_paused === 'boolean') {
          setState(surface.current_paused ? 'delivered' : 'past')
        } else if (surface.status === 'denied') {
          setState('denied')
        } else if (!decisionStarted.current && (surface.status === undefined || surface.status === 'pending')) {
          setState('ready')
        } else throw new Error('unavailable')
      } catch {
        if (active && !decisionInFlight.current && request === sequence && requestGeneration === generation.current) { setConfirmedName(''); setState('unavailable') }
      }
    }
    void revalidate()
    const timer = window.setInterval(() => { void revalidate() }, 15_000)
    const focus = () => { void revalidate() }
    window.addEventListener('focus', focus)
    return () => { active = false; generation.current += 1; window.clearInterval(timer); window.removeEventListener('focus', focus) }
  }, [config?.apiBaseUrl, config?.authToken, approvalId, revision, name])

  async function decide(approved: boolean) {
    if (!config || decisionStarted.current || state !== 'ready') return
    decisionStarted.current = true
    decisionInFlight.current = true
    const requestGeneration = ++generation.current
    setState('submitting')
    try {
      const result = await apiFetch<{ status?: string }>(config, `/chat/routine-pause-approvals/${encodeURIComponent(approvalId)}/decision`, {
        method: 'POST', body: { approved, revision }, retries: 0,
      })
      if (requestGeneration !== generation.current) return
      decisionInFlight.current = false
      setState(result.status === 'delivered' && approved ? 'delivered' : result.status === 'denied' && !approved ? 'denied' : 'unknown')
    } catch {
      if (requestGeneration !== generation.current) return
      decisionInFlight.current = false
      setState('unknown')
    }
  }

  if (state === 'checking') return <p>Kontrollerer godkendelsen…</p>
  if (state === 'unavailable') return <p>Godkendelsen er ikke længere tilgængelig.</p>
  if (state === 'delivered') return <p>Rutinen er sat på pause.</p>
  if (state === 'past') return <p>Pause blev gennemført tidligere.</p>
  if (state === 'denied') return <p>Pause blev afvist.</p>
  if (state === 'unknown') return <p>Resultatet er ukendt. Genindlæs samtalen for at kontrollere godkendelsen.</p>
  return <section aria-label="Godkend rutinepause">
    <p>Vil du sætte rutinen <strong>{confirmedName}</strong> på pause?</p>
    <button type="button" disabled={state !== 'ready'} onClick={() => void decide(true)}>Godkend pause</button>
    <button type="button" disabled={state !== 'ready'} onClick={() => void decide(false)}>Afvis</button>
  </section>
}
