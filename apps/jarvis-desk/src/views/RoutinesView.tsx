import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, Clock3, ExternalLink, Loader2, Pencil, Play, Plus, RotateCcw, Square, Trash2, X } from 'lucide-react'
import type { ApiConfig } from '../lib/api'
import {
  deleteRoutine, getRoutineChatSession, listRoutines, routineAction, runRoutine,
  type Routine, type RoutineAction,
} from '../lib/routinesApi'
import { RoutineRuns } from '../components/routines/RoutineRuns'

import type { RoutineLocation } from '../hooks/useDeskHistory'

type DetailTab = RoutineLocation['tab']

const statusName: Record<string, string> = {
  active: 'Aktiv', paused: 'Pauset', stopped: 'Stoppet', archived: 'Arkiveret', draft: 'Forslag',
}

/**
 * Rutinebiblioteket og den valgte rutines indstillinger.
 *
 * Panelet har BEVIDST ingen egen samtaleflade. Det havde det indtil
 * 15/11-2026 — en hjemmebygget efterligning med husets `MessageRow` og
 * `Composer` sat sammen i hånden, og den manglede hele tiden noget som
 * ChatView har: scroll-koordinatoren, pacing, kontekst-måler, komprimering,
 * tilbagespoling, godkendelses-kort. Bjørn: «rutiner mangler alt det chatview
 * har og kan … kan vi ikk genbruge det chatview og composer vi allerede har?».
 *
 * Svaret er ja, og det kræver ingen ny kode i panelet: `select(id)` sætter
 * `activeId` for HELE appen, og `App` monterer `ChatView` på den. Rutinens
 * session er en almindelig session i `chat_sessions` med en almindelig
 * besked-historik, og afsendelse går til samme `/chat/stream` som chatten
 * bruger. Så «Åbn samtalen» ER genbruget — panelet peger på den, og
 * alt hvad ChatView kan, gælder også her.
 */
export function RoutinesView({ config, currentUserId, role, onClose, onEdit, initialRoutineId, initialTab = 'overview', runId, onNavigate, onOpenSession }: {
  config: ApiConfig
  currentUserId: string
  role: 'owner' | 'partner' | 'member' | 'guest'
  onClose: () => void
  onEdit: (routine: Routine | null) => void
  /** Rutine der skal være valgt når fladen åbnes — fx fra «Kører nu». */
  initialRoutineId?: string | null
  initialTab?: DetailTab
  runId?: string
  onNavigate?: (location?: RoutineLocation) => void
  /** Åbner rutinens session i den RIGTIGE chatvisning. */
  onOpenSession?: (sessionId: string, mode: 'chat' | 'code') => void
}) {
  const [routines, setRoutines] = useState<Routine[] | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(initialRoutineId ?? null)
  const [tab, setTab] = useState<DetailTab>(initialTab)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  // Rutinens session, hentet her fordi panelet ikke længere selv renderer den.
  // Fejler opslaget, skjules knappen — en rutine uden session skal ikke give en
  // død knap, og panelet virker fint uden.
  const [chatSession, setChatSession] = useState<{ session_id: string; mode: 'chat' | 'code' } | null>(null)

  // MOBIL (15/11-2026). Under 760 px deler listen og detaljen én kolonne, så
  // kun én kan vises ad gangen. Før styrede CSS'en det med
  // `:has(.routine-list-row.active)` — men `selected` falder altid tilbage på
  // `visible[0]`, så der var ALTID en aktiv række, og biblioteket blev skjult
  // i samme øjeblik fladen åbnede. Bjørn: «i pwa mobil view kan man ikk se
  // rutine listen når man trykker på rutiner i venstre menu». Nu er det en
  // eksplicit tilstand: listen vises først, detaljen når man vælger.
  const [mobilListe, setMobilListe] = useState(!initialRoutineId)

  const load = useCallback(async () => {
    setError('')
    try { setRoutines(await listRoutines(config)) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Kunne ikke hente rutiner') }
  }, [config])

  useEffect(() => { void load() }, [load])

  // Back/forward only restores presentation. A confirmation never follows a target.
  const navigationVersion = useRef(0)
  const invalidate = useCallback(() => { navigationVersion.current++ }, [])
  useLayoutEffect(() => {
    setSelectedId(initialRoutineId ?? null)
    setMobilListe(!initialRoutineId)
    setTab(initialTab)
    setConfirmDelete(false)
    return invalidate
  }, [initialRoutineId, initialTab, runId, invalidate])

  const show = (id?: string, next: DetailTab = 'overview', run?: string) => {
    invalidate()
    setConfirmDelete(false)
    setSelectedId(id ?? null)
    setMobilListe(!id)
    setTab(next)
    onNavigate?.(id ? { id, tab: next, runId: run } : undefined)
  }

  // Rutiner kan ændre status i baggrunden (migration, auto-pause og runner).
  // En allerede åben flade må derfor ikke fastholde et gammelt "Pauset"-snapshot.
  useEffect(() => {
    const refresh = () => { if (document.visibilityState === 'visible') void load() }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    const timer = window.setInterval(refresh, 30_000)
    return () => {
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
      window.clearInterval(timer)
    }
  }, [load])

  // API'et er den egentlige privacy-grænse. Dette forsvar gør også klienten
  // fail-closed, hvis en fremtidig server ved en fejl sender en for bred liste.
  const visible = useMemo(() => (routines ?? []).filter((routine) =>
    routine.owner_user_id === currentUserId
      || routine.canonical_owner_user_id === currentUserId
      || (role === 'owner' && routine.access_scope === 'system_owner')
  ), [routines, currentUserId, role])
  const personal = visible.filter((routine) => routine.access_scope !== 'system_owner')
  const system = visible.filter((routine) => routine.access_scope === 'system_owner')
  const selected = selectedId
    ? visible.find((routine) => routine.routine_id === selectedId) ?? null
    : visible[0] ?? null
  const selectedRoutineId = selected?.routine_id ?? null

  useEffect(() => {
    if (selected && selected.routine_id !== selectedId) setSelectedId(selected.routine_id)
  }, [selected, selectedId])

  useEffect(() => {
    if (!selectedRoutineId) { setChatSession(null); return }
    let alive = true
    setChatSession(null)
    getRoutineChatSession(config, selectedRoutineId)
      .then((session) => {
        if (alive && (session.mode === 'chat' || session.mode === 'code')) {
          setChatSession({ session_id: session.session_id, mode: session.mode })
        }
      })
      .catch(() => { if (alive) setChatSession(null) })
    return () => { alive = false }
  }, [config, selectedRoutineId])

  const act = async (action: RoutineAction) => {
    if (!selected || busy) return
    setBusy(action); setError(''); setConfirmDelete(false)
    try {
      const updated = await routineAction(config, selected.routine_id, action)
      setRoutines((items) => items?.map((item) => item.routine_id === updated.routine_id ? updated : item) ?? [updated])
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Handlingen kunne ikke udføres') }
    finally { setBusy('') }
  }

  const remove = async () => {
    if (!selected || busy) return
    const version = navigationVersion.current
    setBusy('delete'); setError('')
    try {
      await deleteRoutine(config, selected.routine_id)
      setRoutines((items) => items?.filter((item) => item.routine_id !== selected.routine_id) ?? [])
      if (version === navigationVersion.current) show()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Rutinen kunne ikke slettes') }
    finally { setBusy('') }
  }

  const runNow = async () => {
    if (!selected || busy) return
    const version = navigationVersion.current
    setBusy('run'); setError('')
    try {
      await runRoutine(config, selected.routine_id)
      if (version === navigationVersion.current) show(selected.routine_id, 'runs')
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Rutinen kunne ikke startes') }
    finally { setBusy('') }
  }

  const routineRows = (items: Routine[]) => items.map((routine) => (
    <button key={routine.routine_id} type="button" role="listitem"
      aria-label={`${routine.name} · ${statusName[routine.status] ?? routine.status}`}
      className={`routine-list-row${selected?.routine_id === routine.routine_id ? ' active' : ''}`}
      onClick={() => show(routine.routine_id)}>
      <span className="routine-list-name">{routine.name}</span>
      <span className="routine-list-meta">
        <span className={`routine-dot is-${routine.status}`} />{statusName[routine.status] ?? routine.status}
      </span>
    </button>
  ))

  return (
    <section className={`routines-view${mobilListe ? ' vis-liste' : ''}`}>
      <aside className="routine-library" aria-label="Rutinebibliotek">
        <header className="routine-library-head">
          <div><h1>Rutiner</h1><p>Dit arbejde, der kan køre af sig selv</p></div>
          <button type="button" className="routine-icon-button" aria-label="Luk rutiner" onClick={onClose}><X size={17} /></button>
        </header>
        <button type="button" className="routine-new" onClick={() => onEdit(null)}><Plus size={14} /> Ny rutine</button>
        <div className="routine-list" role="list">
          {!routines && !error && <div className="routine-empty"><Loader2 size={14} className="spin" /> Henter…</div>}
          {personal.length > 0 && <section className="routine-list-group" aria-labelledby="routine-personal-heading">
            <h2 id="routine-personal-heading">Mine rutiner</h2>
            {routineRows(personal)}
          </section>}
          {system.length > 0 && <section className="routine-list-group" aria-labelledby="routine-system-heading">
            <h2 id="routine-system-heading">System · owner</h2>
            {routineRows(system)}
          </section>}
          {routines && visible.length === 0 && <div className="routine-empty">Du har ingen rutiner endnu.</div>}
        </div>
      </aside>

      <main className="routine-detail">
        {error && <p className="routine-error" role="alert">{error}</p>}
        {!selected && selectedId ? (
          <div className="routine-detail-empty">
            <h2 role="status">{routines || error ? 'Rutinen er ikke tilgængelig' : 'Henter rutine…'}</h2>
            <button type="button" className="routine-button secondary" aria-label="Til rutinelisten"
              onClick={() => show()}>
              <ChevronLeft size={14} /> Alle rutiner
            </button>
            <button type="button" className="routine-button secondary" onClick={() => void load()}>Prøv igen</button>
          </div>
        ) : !selected ? (
          <div className="routine-detail-empty"><Clock3 size={24} /><h2>Vælg eller opret en rutine</h2><p>Her ser du hvad rutinen er sat til og hvad den har lavet. Samtalen åbner du i chatvisningen.</p></div>
        ) : (
          <>
            <header className="routine-detail-head">
              <div>
                <button type="button" className="routine-tilbage" aria-label="Til rutinelisten" onClick={() => show()}>
                  <ChevronLeft size={14} /> Alle rutiner
                </button>
                <div className="routine-kicker">{selected.access_scope === 'system_owner' ? 'System · owner' : 'Privat rutine'}</div>
                <h2>{selected.name}</h2>
              </div>
              <div className="routine-actions">
                {chatSession && onOpenSession && (
                  <button className="routine-button primary" type="button"
                    onClick={() => onOpenSession(chatSession.session_id, chatSession.mode)}>
                    <ExternalLink size={13} /> Åbn samtalen
                  </button>
                )}
              </div>
            </header>
            <div className="routine-actions routine-actions-bar">
              {selected.status === 'active' && <button className="routine-button secondary" type="button" onClick={() => void act('pause')}>Pause</button>}
              {selected.status === 'paused' && <button className="routine-button secondary" type="button" onClick={() => void act('resume')}><RotateCcw size={13} /> Genoptag</button>}
              {selected.status === 'stopped' && <button className="routine-button secondary" type="button" onClick={() => void act('restart')}><RotateCcw size={13} /> Start igen</button>}
              {selected.status === 'active' && <button className="routine-button secondary" type="button" onClick={() => void runNow()}><Play size={13} /> Kør nu</button>}
              {!['stopped', 'archived'].includes(selected.status) && <button className="routine-button secondary" type="button" aria-label="Stop rutine" onClick={() => void act('stop')}><Square size={12} /> Stop</button>}
              <button className="routine-button secondary" type="button" aria-label="Redigér rutine" onClick={() => onEdit(selected)}><Pencil size={13} /> Redigér</button>
            </div>
            <nav className="routine-tabs" role="tablist" aria-label="Rutineindhold">
              {([['overview', 'Overblik'], ['runs', 'Kørsler'], ['access', 'Adgang']] as const).map(([key, label]) => (
                <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => show(selected.routine_id, key)}>{label}</button>
              ))}
            </nav>
            <div className="routine-detail-body">
              {tab === 'overview' && <RoutineOverview routine={selected} />}
              {tab === 'runs' && <RoutineRuns key={selected.routine_id} config={config} routineId={selected.routine_id}
                runId={runId} onSelectRun={onNavigate ? id => show(selected.routine_id, 'runs', id) : undefined}
                instruction={selected.instruction} onOpenSession={onOpenSession} />}
              {tab === 'access' && <RoutineAccess routine={selected} />}
              <div className="routine-danger-zone">
                <div><strong>Slet rutine</strong><span>Fjerner definition, kørsler og privat indhold permanent.</span></div>
                {!confirmDelete
                  ? <button type="button" className="routine-button danger" aria-label="Slet rutine" onClick={() => setConfirmDelete(true)}><Trash2 size={13} /> Slet</button>
                  : <div className="routine-confirm"><button type="button" className="routine-button secondary" onClick={() => setConfirmDelete(false)}>Fortryd</button><button type="button" className="routine-button danger" aria-label="Bekræft sletning" onClick={() => void remove()}>Bekræft sletning</button></div>}
              </div>
            </div>
          </>
        )}
      </main>
    </section>
  )
}

function RoutineOverview({ routine }: { routine: Routine }) {
  return <div className="routine-overview">
    <section><h3>Instruktion</h3><p className="routine-instruction">{routine.instruction}</p></section>
    <div className="routine-facts">
      <section><h3>Status</h3><span className={`routine-status is-${routine.status}`}>{statusName[routine.status] ?? routine.status}</span></section>
      <section><h3>Udløser</h3><p>{routine.trigger_kind}</p></section>
      <section><h3>Område</h3><p>{routine.capability_scope}</p></section>
      <section><h3>Version</h3><p>{routine.version}</p></section>
    </div>
  </div>
}

function RoutineAccess({ routine }: { routine: Routine }) {
  const system = routine.access_scope === 'system_owner'
  return <div className="routine-access">
    <h3>{system ? 'System · owner' : 'Kun dig'}</h3>
    <p>{system
      ? 'Denne systemrutine leveres kun til owner. Andre brugeres private indhold er ikke tilgængeligt.'
      : 'Kun du kan læse definitionen, kørslerne og resultaterne. Indholdet lægges aldrig ind i andre samtaler.'}</p>
  </div>
}
