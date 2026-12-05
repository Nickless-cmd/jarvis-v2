import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../../lib/api'
import {
  agentHandling, getAgentDetalje, sendTilAgent,
  type AgentDetail,
} from '../../lib/agentPoolApi'
import type { AgentReference } from '../../lib/environmentEvidence'
import { bucketLabel, erKontraktAaben, getKontraktAgent, kvitterKontrakt, type ContractDetail } from '../../lib/agentContractApi'
import { AgentContractSection } from './AgentContractSection'

import { agentErAktiv } from '../../lib/agentSynlighed'

function tid(value?: string | null): string {
  if (!value) return '–'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? String(value).slice(0, 16)
    : date.toLocaleString('da-DK', {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    })
}

// Samme regel som Miljoe-feltet bruger — to steder med hver sin liste over
// «aktive» statusser ville drive fra hinanden i stilhed.
const statusErAktiv = agentErAktiv

export function AgentInspector({
  config, agent, canMessage, onChanged,
}: {
  config: ApiConfig
  agent: AgentReference
  canMessage: boolean
  onChanged?: () => void | Promise<void>
}) {
  const [detail, setDetail] = useState<AgentDetail | null>(null)
  // Kontrakt-projektionen (G). undefined = endnu ikke afgjort; null = agenten har ingen kontrakt for denne bruger
  // (en gammel scout), og inspectoren viser så sin hidtidige visning uændret. De gamle STYRE-knapper vises kun
  // ved null — aldrig mens det er uafgjort, så man ikke kan trykke en gammel Stop på en kontrakt-agent.
  const [kontrakt, setKontrakt] = useState<ContractDetail | null | undefined>(undefined)
  const [kontraktFejl, setKontraktFejl] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Hvilken agent er panelet PAA lige nu. Uden den skriver et sent svar fra
  // den forrige agent sig ind under den nyes id: klik agent 1, klik straks
  // agent 2 — overskriften siger 2, koerslerne er 1's. Og lander A's svar
  // efter B's, vinder A permanent.
  const aktuelRef = useRef(agent.agentId)

  const load = useCallback(async (background = false) => {
    const bedtOm = agent.agentId
    if (background) setRefreshing(true)
    else setLoading(true)
    try {
      // Begge kilder ved siden af hinanden: den gamle MC-detalje (kun ejer) og kontrakt-projektionen (enhver
      // bruger, for sine egne agenter). Fejler den ene, bærer den anden — men fejler BEGGE, er det en fejl.
      const [gammel, ny] = await Promise.allSettled([
        getAgentDetalje(config, bedtOm), getKontraktAgent(config, bedtOm),
      ])
      if (aktuelRef.current !== bedtOm) return      // panelet er gaaet videre
      const kontraktVaerdi = ny.status === 'fulfilled' ? ny.value : null
      setKontrakt(kontraktVaerdi)
      setKontraktFejl(ny.status === 'rejected'
        ? (ny.reason instanceof Error ? ny.reason.message : 'Kontraktvisningen kunne ikke hentes') : '')
      if (gammel.status === 'fulfilled') setDetail(gammel.value)
      else if (!kontraktVaerdi) throw gammel.reason
      setError('')
    } catch (reason) {
      if (aktuelRef.current !== bedtOm) return
      setError(reason instanceof Error ? reason.message : 'Agentdetaljen kunne ikke hentes')
    } finally {
      if (aktuelRef.current === bedtOm) {
        setLoading(false)
        setRefreshing(false)
      }
    }
  }, [agent.agentId, config])

  useEffect(() => {
    // Ny agent = tom tavle. Ellers staar den forriges data under det nye id,
    // mens hentningen loeber.
    aktuelRef.current = agent.agentId
    setDetail(null)
    setKontrakt(undefined)
    setKontraktFejl('')
    setError('')
    setNotice('')
  }, [agent.agentId])

  useEffect(() => { void load() }, [load])

  // Kontrakt-agenten er «aktiv» når dens assignment er åbent (kører ELLER venter) — en ventende agent skal
  // også følges, ellers ser man aldrig at en approval er afgjort. Ellers gælder den gamle statusregel.
  const pollAktiv = kontrakt ? erKontraktAaben(kontrakt.agent) : statusErAktiv(detail?.status)

  useEffect(() => {
    if (!pollAktiv) return
    const interval = window.setInterval(() => {
      if (!document.hidden) void load(true)
    }, 3000)
    return () => window.clearInterval(interval)
  }, [pollAktiv, load])

  const runAction = async (action: 'cancel' | 'suspend' | 'resume' | 'expire') => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await agentHandling(config, agent.agentId, action)
      setNotice(action === 'cancel' ? 'Agenten er stoppet'
        : action === 'expire' ? 'Agenten er lukket som udløbet'
          : action === 'suspend' ? 'Markeret som pauset i databasen'
            : 'Agenten er sat i gang igen')
      await load(true)
      await onChanged?.()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Handlingen fejlede')
    } finally {
      setBusy(false)
    }
  }

  /**
   * Kvittér for agentens assignment — manuelt.
   *
   * Bjørn 6/12-2026: «agent panelet du bygget før mangler en knap til at
   * kvittere for agenten manuelt». `kvitterKontrakt` findes i API-laget og
   * bruges af JobsPanel-rækkerne, men agentens EGET panel havde den ikke: man
   * kunne se at en agent ventede på en kvittering, og ikke gøre noget ved det
   * uden at forlade panelet.
   *
   * Kvitteringen er ikke en godkendelse af RESULTATET — den siger «jeg har set
   * at du er færdig». Om arbejdet faktisk er færdigt, er en anden beslutning
   * (og den ligger hos ejeren, jf. `frigiv_for_assignment`, der mapper
   * agentens «completed» til `paused`).
   */
  const kvitter = async () => {
    if (!kontrakt?.agent.assignment_id) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await kvitterKontrakt(config, kontrakt.agent.assignment_id)
      setNotice('Agenten er kvitteret')
      await load(true)
      await onChanged?.()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Kvitteringen fejlede')
    } finally {
      setBusy(false)
    }
  }

  const send = async (tekstOverstyring?: string) => {
    // Teksten kan komme fra FELTET i stedet for fra `draft`: Enter-handleren
    // sender `event.currentTarget.value`, fordi React-state kan vaere et tick
    // bagud i forhold til DOM'en under last. Maalt i Composer 18/11-2026:
    // samme moenster sendte beskeden uden sit sidste tegn.
    const message = (tekstOverstyring ?? draft).trim()
    if (!message || busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await sendTilAgent(config, agent.agentId, message)
      setDraft('')
      setNotice('Beskeden er lagt i agentens tråd')
      await load(true)
      await onChanged?.()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Beskeden kunne ikke sendes')
    } finally {
      setBusy(false)
    }
  }

  const status = kontrakt ? bucketLabel(kontrakt.agent.bucket) : (detail?.status ?? agent.status)
  const active = kontrakt ? erKontraktAaben(kontrakt.agent) : statusErAktiv(status)
  const finished = !!detail && kontrakt === null && !active
  const runs = detail?.runs ?? []
  // Summér prisen fra koerslerne. null (ikke 0) naar INGEN koersel har et
  // beloeb — «ingen data» og «gratis» er ikke det samme.
  const prisRaekker = runs.filter((r) => typeof r.cost_usd === 'number')
  const pris = prisRaekker.length ? prisRaekker.reduce((sum, r) => sum + (r.cost_usd ?? 0), 0) : null
  const messages = detail?.messages ?? []

  return (
    <div className="inspector-body agent-inspector">
      <section className="inspector-section">
        <div className="inspector-kicker">Agent</div>
        <div className="agent-inspector-role">{detail?.role || kontrakt?.agent.role || agent.role || 'Agent'}</div>
        <div className="agent-inspector-goal">{detail?.goal || kontrakt?.agent.goal || agent.goal || 'Intet mål registreret'}</div>
        <dl className="inspector-facts">
          <div><dt>ID</dt><dd className="inspector-mono">{agent.agentId}</dd></div>
          <div><dt>Status</dt><dd className={status === 'failed' || kontrakt?.agent.attention ? 'agent-status-error' : ''}>{status || 'ukendt'}</dd></div>
          {detail?.model && <div><dt>Model</dt><dd>{detail.model}</dd></div>}
          {/* Pris og antal koersler stod i Agent Pool-overlayet foer refaktoren
              og forsvandt med den. «Se alt» var hele pointen med den flade. */}
          {detail && <div><dt>Kørsler</dt><dd>{runs.length.toLocaleString('da-DK')}</dd></div>}
          {pris !== null && (
            <div><dt>Pris</dt><dd>{pris.toLocaleString('da-DK', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 })}</dd></div>
          )}
          {/* «0» under hentningen er ikke til at skelne fra en agent der intet
              har brugt — og tokens_burned er NOT NULL DEFAULT 0 i skemaet, saa
              nul ER aegte data naar det foerst er hentet. */}
          <div><dt>Tokens</dt><dd>{detail
            ? Number(detail.tokens_burned ?? detail.tokens ?? 0).toLocaleString('da-DK')
            : kontrakt ? kontrakt.agent.tokens.toLocaleString('da-DK') : '—'}</dd></div>
        </dl>
        {detail?.last_error && (
          // Var med i Agent Pool-overlayet foer refaktoren og forsvandt uden
          // erstatning. Feltet er typet i agentPoolApi — det blev bare aldrig
          // vist. En fejlet agent uden sin fejl er ikke til megen nytte.
          <div className="agent-last-error" role="status">Fejl: {detail.last_error}</div>
        )}
        {refreshing && <div className="agent-refreshing">Opdaterer…</div>}
      </section>

      {/* canMessage gater BEGGE dele. Composeren gjorde det allerede; knapperne
          gjorde ikke — og de er de farligste af de to: Stop og «Luk som
          udloebet» afbryder en koersel, mens en besked blot lander i en koe. */}
      {kontraktFejl && <div className="agent-feedback is-error" role="alert">{kontraktFejl}</div>}
      {kontrakt && (
        <AgentContractSection config={config} detail={kontrakt} canMessage={canMessage}
                              onChanged={async () => { await load(true); await onChanged?.() }} />
      )}

      {/* Manuel kvittering (6/12-2026). Vises naar agenten har et assignment —
          ogsaa et der ikke laengere koerer, for det er netop dér en kvittering
          mangler. Uden knappen kunne man se ventetilstanden men ikke afslutte
          den herfra. */}
      {kontrakt?.agent.assignment_id && canMessage && (
        <section className="inspector-section">
          <div className="inspector-kicker">Kvittering</div>
          <p className="inspector-empty">
            Kvittér for agentens opgave. Det bekræfter at du har set den er
            færdig — ikke at resultatet er godkendt.
          </p>
          <div className="agent-actions">
            <button type="button" disabled={busy} onClick={() => void kvitter()}>
              Kvittér for agenten
            </button>
          </div>
        </section>
      )}

      {kontrakt === null && active && canMessage && (
        <section className="inspector-section">
          <div className="inspector-kicker">Kontrol</div>
          <div className="agent-actions">
            <button type="button" disabled={busy} onClick={() => void runAction('cancel')}>Stop</button>
            <button type="button" disabled={busy} onClick={() => void runAction('suspend')}>Marker pauset</button>
            <button type="button" disabled={busy} onClick={() => void runAction('resume')}>Genoptag</button>
            <button type="button" disabled={busy} onClick={() => void runAction('expire')}>Luk som udløbet</button>
          </div>
        </section>
      )}

      {kontrakt === null && canMessage && active && (
        <section className="inspector-section">
          <div className="inspector-kicker">Besked</div>
          <div className="agent-composer">
            <input
              aria-label="Besked til agenten"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) void send(event.currentTarget.value)
              }}
              placeholder="Send en besked til agenten"
            />
            <button type="button" disabled={busy || !draft.trim()} onClick={() => void send()}>Send</button>
          </div>
        </section>
      )}

      {finished && canMessage && (
        <div className="agent-finished">Agenten er afsluttet og kan ikke modtage beskeder.</div>
      )}
      {error && (
        <div className="agent-feedback is-error" role="alert">
          {error}
          {/* Pollingen gater paa detail?.status. Fejler den FOERSTE hentning,
              er detail null, og saa poller ingenting — uden den her knap er
              panelet en blindgyde til man lukker og aabner det igen. */}
          <button type="button" className="agent-retry" onClick={() => void load()} disabled={loading}>
            Prøv igen
          </button>
        </div>
      )}
      {notice && <div className="agent-feedback">{notice}</div>}

      {!kontrakt && <section className="inspector-section">
        <div className="inspector-kicker">Kørsler</div>
        {loading && !detail ? <div className="inspector-empty">Henter…</div> : (
          <div className="agent-run-list">
            {runs.map((run) => (
              <article key={run.run_id ?? `${run.started_at}-${run.status}`}>
                <div><strong>{run.status || 'ukendt'}</strong><span>{tid(run.started_at)}</span></div>
                <p>{run.output_summary || run.failure_reason || run.input_summary || 'Intet resumé'}</p>
                {(run.model || typeof run.input_tokens === 'number' || typeof run.output_tokens === 'number') && (
                  <div className="agent-run-meta">
                    {run.model && <span>{run.model}</span>}
                    {typeof run.input_tokens === 'number' && <span>ind {run.input_tokens.toLocaleString('da-DK')}</span>}
                    {typeof run.output_tokens === 'number' && <span>ud {run.output_tokens.toLocaleString('da-DK')}</span>}
                  </div>
                )}
              </article>
            ))}
            {!runs.length && <div className="inspector-empty">Ingen kørsler.</div>}
          </div>
        )}
      </section>}

      {!kontrakt && <section className="inspector-section">
        <div className="inspector-kicker">Beskeder</div>
        <div className="agent-message-list">
          {messages.slice(-20).map((message, index) => (
            <article key={message.message_id ?? index}>
              <div><strong>{message.role || message.direction || 'besked'}</strong><span>{tid(message.created_at)}</span></div>
              <p>{message.content}</p>
            </article>
          ))}
          {!messages.length && <div className="inspector-empty">Ingen beskeder.</div>}
        </div>
      </section>}
    </div>
  )
}
