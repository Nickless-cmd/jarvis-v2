import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronRight, Loader2 } from 'lucide-react'
import { getSession, type ApiConfig } from '../../lib/api'
import { MarkdownRenderer } from '../rich/MarkdownRenderer'
import {
  getRoutineRun, listOriginSessions, listRoutineEvents, listRoutineRuns,
  type RoutineEvent, type RoutineRun,
} from '../../lib/routinesApi'

const visiblePayload = (payload: Record<string, unknown> | undefined): string[] => {
  if (!payload) return []
  // Explicit allow-list: the API has already authorized and decrypted this
  // owner's event. Keep internal identifiers/arguments out, but show the
  // observable model text, tool name/output and terminal summaries.
  const keys = [
    'visible', 'summary', 'message', 'result', 'text', 'name', 'output',
    'diagnostic_code', 'status',
  ]
  return keys.flatMap((key) => {
    const value = payload[key]
    return typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
      ? [String(value)] : []
  })
}

export function RoutineRuns({ config, routineId, instruction, onOpenSession, runId, onSelectRun }: {
  config: ApiConfig
  routineId: string
  runId?: string
  onSelectRun?: (id: string) => void
  /** Rutinens opgave. Bjørn 27/10-2026: en kørsel skal vise opgave + svar —
   *  opgaven er det mennesket bad om, svaret er det de fik. Alt andet er log. */
  instruction?: string
  /** Åbner en oprindelses-session. En system-rutine har ingen kørsler, så
   *  dens indhold kan kun ses ved at åbne sessionen (15/11-2026). */
  onOpenSession?: (sessionId: string, mode: 'chat' | 'code') => void
}) {
  const [runs, setRuns] = useState<RoutineRun[] | null>(null)
  const [originSessioner, setOriginSessioner] = useState<{ session_id: string; title: string; updated_at: string }[] | null>(null)
  const [localRun, setLocalRun] = useState<string>()
  const wanted = onSelectRun ? runId : localRun ?? runId
  const selectedRow = runs?.find(run => run.routine_id === routineId && run.run_id === wanted)
  const selected = selectedRow?.run_id
  const status = selectedRow?.status
  const activeRow = useRef<HTMLButtonElement>(null)
  const [detail, setDetail] = useState<RoutineRun | null>(null)
  const [events, setEvents] = useState<RoutineEvent[] | null>(null)
  const [error, setError] = useState('')

  const [listError, setListError] = useState('')
  const sessionRequest = useRef<symbol | null>(null)

  useEffect(() => {
    let alive = true
    let pending = false
    setRuns(null); setOriginSessioner(null); setLocalRun(undefined); setListError('')
    const loadRuns = async () => {
      if (pending) return
      pending = true
      try {
        const items = await listRoutineRuns(config, routineId)
        if (!alive) return
        setRuns(items.filter(row => row.routine_id === routineId))
        setListError('')
      } catch (reason) {
        if (alive) setListError(reason instanceof Error ? reason.message : 'Kunne ikke hente kørsler')
      } finally {
        pending = false
      }
    }
    const refresh = () => { if (document.visibilityState === 'visible') void loadRuns() }
    void loadRuns()
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    const timer = window.setInterval(refresh, 30_000)
    // System-rutiner («System · heartbeat», «System · dream», «System · wakeup»)
    // har nul `routine_runs` — deres spor er autonome sessioner. Uden dette
    // opslag stod fanen tom og det så ud som om rutinen aldrig havde kørt
    // (Bjørn 15/11-2026: «så jeg kan aldrig se hvad der sker i sessionerne»).
    listOriginSessions(config, routineId).then((items) => { if (alive) setOriginSessioner(items) })
      .catch(() => { if (alive) setOriginSessioner([]) })
    return () => {
      alive = false
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [config, routineId])

  const openSession = async (sessionId: string) => {
    const request = Symbol(sessionId)
    sessionRequest.current = request
    try {
      const { session } = await getSession(config, sessionId)
      if (request !== sessionRequest.current) return
      if (session.id !== sessionId || (session.kind !== 'chat' && session.kind !== 'code')) {
        throw new Error('Samtalens mode kunne ikke verificeres')
      }
      onOpenSession?.(sessionId, session.kind)
    } catch (reason) {
      if (request === sessionRequest.current) setError(reason instanceof Error ? reason.message : 'Kunne ikke åbne samtalen')
    }
  }

  // Only restore runs present in the current routine's authorised list.
  useLayoutEffect(() => {
    setError('')
    return () => { sessionRequest.current = null }
  }, [config, routineId, selected])

  useLayoutEffect(() => {
    if (!selected) return
    const button = activeRow.current
    button?.focus({ preventScroll: true })
    button?.scrollIntoView?.({ block: 'nearest' })
  }, [selected])

  // Genlæs kun resultat og log ved nyt valg eller statusskift. En opdatering
  // i baggrunden må ikke flytte tastaturfokus eller lukke en åben log.
  useLayoutEffect(() => {
    setDetail(null)
    setEvents(null)
    if (!selected) return
    let alive = true
    setError('')
    void getRoutineRun(config, selected).then(item => {
      if (!alive) return
      if (item.run_id !== selected || item.routine_id !== routineId) {
        setError('Kørslen er ikke længere tilgængelig.')
        return
      }
      setDetail(item)
    }).catch(reason => {
      if (alive) setError(reason instanceof Error ? reason.message : 'Kunne ikke hente kørslen')
    })
    void listRoutineEvents(config, selected).then(items => {
      if (alive) setEvents(items.filter(item => !item.run_id || item.run_id === selected))
    }).catch(reason => {
      if (alive) setError(reason instanceof Error ? reason.message : 'Kunne ikke hente hændelser')
    })
    return () => { alive = false }
  }, [config, routineId, selected, status])

  if (!runs && !listError) return <div className="routine-empty"><Loader2 size={14} className="spin" /> Henter kørsler…</div>
  return (
    <div className="routine-runs">
      {listError && <p className="routine-error" role="alert">{listError}</p>}
      {error && <p className="routine-error" role="alert">{error}</p>}
      {runs && wanted && !selected && <p className="routine-empty" role="status">Kørslen er ikke længere tilgængelig.</p>}
      {!wanted && runs?.length === 0 && (originSessioner?.length ?? 0) === 0 && (
        <p className="routine-empty">Rutinen har ikke kørt endnu.</p>
      )}
      {(originSessioner?.length ?? 0) > 0 && (
        <section className="routine-origin" aria-label="Rutinens sessioner">
          <h4>Sessioner</h4>
          <p className="routine-origin-note">
            Rutinen har ingen kørsler i kørsels-loggen — dens arbejde ligger i
            disse sessioner.
          </p>
          {originSessioner?.map((session) => (
            <button
              key={session.session_id}
              type="button"
              className="routine-run-row"
              onClick={() => { void openSession(session.session_id) }}
            >
              <ChevronRight size={14} />
              <span className="routine-origin-titel">{session.title || session.session_id}</span>
              <time>{new Date(session.updated_at).toLocaleString('da-DK')}</time>
            </button>
          ))}
        </section>
      )}
      {runs?.map((run) => (
        <div className="routine-run" key={run.run_id}>
          <button type="button" className="routine-run-row" aria-expanded={selected === run.run_id}
            ref={selected === run.run_id ? activeRow : undefined}
            onClick={() => (onSelectRun ?? setLocalRun)(run.run_id)}>
            <ChevronRight size={14} /> <span className={`routine-status is-${run.status}`}>{run.status}</span>
            <time>{new Date(run.created_at).toLocaleString('da-DK')}</time>
          </button>
          {selected === run.run_id && (
            <div className="routine-run-detail">
              {!detail && !error && <p className="routine-empty"><Loader2 size={13} className="spin" /> Henter resultat…</p>}
              {instruction && (
                <section className="routine-task" aria-label="Rutinens opgave">
                  <h4>Opgave</h4>
                  <p className="routine-task-text">{instruction}</p>
                </section>
              )}
              {detail?.result && (
                <section className="routine-result" aria-label="Rutinens resultat">
                  <h4>Svar</h4>
                  <div className="routine-result-text jarvis-body">
                    <MarkdownRenderer text={detail.result} streaming={false} />
                  </div>
                </section>
              )}
              {detail && !detail.result && (
                <p className="routine-empty">
                  {detail.status === 'succeeded'
                    ? 'Kørslen lykkedes, men gemte intet tekstresultat.'
                    : `Ingen resultattekst (status: ${detail.status}).`}
                </p>
              )}
              {detail?.diagnostic_code && (
                <p className="routine-error" role="alert">Diagnose: {detail.diagnostic_code}</p>
              )}
              <details className="routine-events">
                <summary>Teknisk log ({events?.length ?? 0} hændelser)</summary>
                <ol className="routine-timeline" aria-label="Kørselshændelser">
                  {!events && <li className="routine-empty"><Loader2 size={13} className="spin" /> Henter hændelser…</li>}
                  {events?.map((event) => (
                    <li key={event.event_id}>
                      <span className="routine-event-kind">{event.kind.replaceAll('_', ' ')}</span>
                      {visiblePayload(event.payload).map((line, index) => <span key={index}>{line}</span>)}
                      <time>{new Date(event.created_at).toLocaleTimeString('da-DK')}</time>
                    </li>
                  ))}
                </ol>
              </details>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
