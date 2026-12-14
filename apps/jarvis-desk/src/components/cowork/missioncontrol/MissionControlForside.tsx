import { useState } from 'react'
import {
  CalendarDays, Code2, FileText, Hourglass, Package, Play, RefreshCw, TriangleAlert, Users,
} from 'lucide-react'
import { ArbejdePage, FoldeSektion, Sektion, StatKort, StatRaekke } from '../page/ArbejdePage'
import { useMcForside, RUNS_LOFT } from '../../../hooks/useMcForside'
import type { CoworkKilder } from '../../../hooks/useCoworkData'
import type { ApiConfig } from '../../../lib/api'
import { spandForRun, type ActiveAgent, type QueueItem, type ShareDecision } from '../../../lib/coworkApi'
import type { McRun } from '../../../lib/missionControlApi'
import { rutineTitel, type Routine } from '../../../lib/routinesApi'
import { alder, frisk, kildeNote, type Kilde } from '../../../lib/kilde'
import type { Tab } from './MissionControl'

const DOEGN = 24 * 3600_000
const UKENDT = '—'

/** Fejl i døgnet. Fylder svaret loftet uden at nå et døgn tilbage, er tallet en nedre grænse. */
function fejlIDoegnet(runs: McRun[], nu: number): { antal: number; mindst: boolean } {
  const tid = (r: McRun) => Date.parse(r.finished_at || r.started_at || '')
  const antal = runs.filter((r) => spandForRun(String(r.status || '')) === 'fejlet' && nu - tid(r) < DOEGN).length
  const mindst = runs.length >= RUNS_LOFT && runs.every((r) => !(nu - tid(r) >= DOEGN))
  return { antal, mindst }
}

const arbejder = (a: ActiveAgent) => ['active', 'starting', 'running'].includes(a.status)

/** Kun et udtrykkeligt `run_at` er et kendt næste tidspunkt. Serveren udleverer
 *  ikke de øvrige, og klienten regner dem ikke ud (det ville være en anden scheduler). */
function foersteTid(rutiner: Routine[], nu: number): number | null {
  const tider = rutiner.map((r) => Date.parse(String(r.trigger_config?.run_at ?? ''))).filter((t) => t > nu)
  return tider.length ? Math.min(...tider) : null
}

const dato = (t: number | string) =>
  new Date(t).toLocaleString('da-DK', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export function MissionControlForside({
  config, isOwner, queue, agents, kilder, shareGuard, onResolveQueue, onResolveShare, onDetalje, onSeLeverancer,
}: {
  config: ApiConfig | undefined
  isOwner: boolean
  queue: QueueItem[]
  agents: ActiveAgent[]
  kilder: CoworkKilder
  shareGuard: ShareDecision[]
  onResolveQueue: (id: string, decision: 'approve' | 'reject') => void
  onResolveShare: (id: string, shared: boolean) => void
  onDetalje: (tab: Tab) => void
  onSeLeverancer: () => void
}) {
  const f = useMcForside(config, isOwner)
  const [aaben, setAaben] = useState<string | null>(null)
  const nu = Date.now()

  const share = isOwner ? shareGuard : []
  const ventKilder: Kilde<unknown>[] = isOwner ? [kilder.queue, kilder.shareGuard] : [kilder.queue]
  const ventKendt = ventKilder.every((k) => k.data !== null)
  const ventNote = ventKilder.map((k) => kildeNote(k, nu)).find(Boolean)
  const venter = queue.length + share.length

  const aktive = f.aktive.data
  const fejl = f.runs.data ? fejlIDoegnet(f.runs.data, nu) : null
  const agentAntal = isOwner && kilder.agents.data ? agents.filter(arbejder).length : null
  const kunEjer = isOwner ? undefined : 'Kun for ejeren'

  // «Alt roligt» kræver at alt er læst friskt OG at der ingen fejl er.
  const alleFriske = isOwner
    && [f.aktive, f.runs, ...ventKilder, kilder.agents].every((k) => frisk(k, nu))
  const nogetForaeldet = [f.aktive, ...ventKilder, ...(isOwner ? [f.runs, kilder.agents] : [])]
    .some((k) => !frisk(k, nu))
  const status = nogetForaeldet ? { tone: 'ukendt', live: 'Ukendt', tekst: 'Status kan ikke bekræftes' }
    : fejl && fejl.antal > 0 ? { tone: 'fejl', live: 'Live', tekst: `${fejl.antal} fejl` }
    : alleFriske ? { tone: 'ro', live: 'Live', tekst: 'Alt roligt' }
    : { tone: 'ro', live: 'Live', tekst: 'Egne data' }

  const planlagte = f.rutiner.data?.filter((r) =>
    r.status === 'active' && (r.trigger_kind === 'schedule' || r.trigger_kind === 'interval')) ?? null
  const foerste = planlagte ? foersteTid(planlagte, nu) : null

  const leverancer = f.sideopgaver.data
    ?.filter((s) => s.status === 'completed')
    .sort((a, b) => String(b.resolved_at ?? '').localeCompare(String(a.resolved_at ?? ''))) ?? null

  const resume = (k: Kilde<unknown>, tekst: string) => kildeNote(k, nu) ?? tekst

  return (
    <ArbejdePage
      title="Mission Control"
      subtitle="Overblik, styring og koordinering af Jarvis’ arbejde."
      status={
        <span className={`arbejde-status arbejde-status--${status.tone}`} role="status">
          <i aria-hidden="true" /> <b>{status.live}</b> · {status.tekst}
        </span>
      }
      action={<button type="button" className="arbejde-knap" onClick={() => onDetalje('oversigt')}>Alle visninger</button>}
    >
      <StatRaekke>
        <StatKort icon={<Play size={17} />} tone="accent" label="Igangværende kørsler"
          value={`${aktive ? aktive.length : UKENDT} aktive`} note={kildeNote(f.aktive, nu)} />
        <StatKort icon={<Hourglass size={17} />} tone="warn" label="Kræver din handling"
          value={`${ventKendt ? venter : UKENDT} afventer`} note={ventNote} />
        <StatKort icon={<TriangleAlert size={17} />} tone="error" label="Sidste 24 timer"
          value={`${fejl ? `${fejl.mindst ? '≥' : ''}${fejl.antal}` : UKENDT} fejl`}
          note={kunEjer ?? kildeNote(f.runs, nu)} />
        <StatKort icon={<Users size={17} />} label="Arbejder nu"
          value={`${agentAntal ?? UKENDT} agenter`} note={kunEjer ?? kildeNote(kilder.agents, nu)} />
      </StatRaekke>

      <Sektion id="afventer" title="Afventer dig" count={ventKendt ? String(venter) : UKENDT}
        onSeAlle={() => onDetalje('godkendelser')}>
        {ventNote && <p className="arbejde-tom">Godkendelser: {ventNote}</p>}
        {ventKendt && !ventNote && venter === 0 && <p className="arbejde-tom">Ingen afventende godkendelser</p>}
        {queue.slice(0, 3).map((it) => (
          <div key={it.id} className="arbejde-post">
            <div className="arbejde-raekke arbejde-raekke--hoej">
              {it.kind === 'file_edit' ? <Code2 size={16} /> : <FileText size={16} />}
              <span className="arbejde-raekke-tekst"><strong>{it.title}</strong><small>{it.detail || it.source}</small></span>
              <span className="arbejde-maerke">approval</span>
              <button type="button" className="arbejde-knap" aria-expanded={aaben === it.id}
                onClick={() => setAaben(aaben === it.id ? null : it.id)}>Vis</button>
              <button type="button" className="arbejde-knap arbejde-knap--primaer"
                onClick={() => onResolveQueue(it.id, 'approve')}>Godkend</button>
            </div>
            {aaben === it.id && (
              <div className="arbejde-detalje">
                <p>{it.detail || 'Ingen beskrivelse.'}</p>
                <small>Kilde: {it.source}</small>
                {it.diff && <pre className="cowork-diff">{it.diff}</pre>}
                <button type="button" className="arbejde-knap" onClick={() => onResolveQueue(it.id, 'reject')}>Afvis</button>
              </div>
            )}
          </div>
        ))}
        {share.slice(0, Math.max(0, 3 - queue.length)).map((d) => (
          <div key={d.id} className="arbejde-post">
            <div className="arbejde-raekke arbejde-raekke--hoej">
              <Code2 size={16} />
              <span className="arbejde-raekke-tekst">
                <strong>Deling: nævner {d.mentioned_users.join(', ')}</strong><small>{d.text_preview}</small>
              </span>
              <span className="arbejde-maerke">review</span>
              <span className="arbejde-tid">{Date.parse(d.created_at) ? `${alder(nu - Date.parse(d.created_at))} siden` : ''}</span>
              <button type="button" className="arbejde-knap arbejde-knap--primaer" aria-expanded={aaben === d.id}
                onClick={() => setAaben(aaben === d.id ? null : d.id)}>Review</button>
            </div>
            {aaben === d.id && (
              <div className="arbejde-detalje">
                <p>{d.text_preview}</p>
                <button type="button" className="arbejde-knap" onClick={() => onResolveShare(d.id, true)}>Okay at dele</button>
                <button type="button" className="arbejde-knap" onClick={() => onResolveShare(d.id, false)}>Hold privat</button>
              </div>
            )}
          </div>
        ))}
      </Sektion>

      <Sektion id="aktive" title="Aktive kørsler" count={aktive ? String(aktive.length) : UKENDT}
        onSeAlle={() => onDetalje('runs')}>
        {kildeNote(f.aktive, nu) && <p className="arbejde-tom">Aktive kørsler: {kildeNote(f.aktive, nu)}</p>}
        {frisk(f.aktive, nu) && aktive?.length === 0 && <p className="arbejde-tom">Ingen aktive kørsler</p>}
        {/* Ingen af kilderne har en fremdrift i procent — derfor ingen bjælke. */}
        {aktive?.map((r) => (
          <div key={r.id} className="arbejde-raekke">
            <RefreshCw size={15} />
            <span className="arbejde-raekke-linje"><strong>{r.navn}</strong> — {r.detalje}</span>
            <span className="arbejde-tid">{r.startet && Date.parse(r.startet) ? alder(nu - Date.parse(r.startet)) : ''}</span>
          </div>
        ))}
      </Sektion>

      <div className="arbejde-folder">
        <FoldeSektion id="rutiner" icon={<CalendarDays size={16} />} title="Næste rutiner"
          count={planlagte ? String(planlagte.length) : UKENDT}
          resume={resume(f.rutiner, foerste ? `Første kendte: ${dato(foerste)}`
            : planlagte?.length ? 'Næste tidspunkt oplyses ikke' : 'Ingen planlagte rutiner')}>
          {planlagte?.map((r) => (
            <div key={r.routine_id} className="arbejde-raekke">
              <span className="arbejde-raekke-linje">{rutineTitel(r)}</span>
              <span className="arbejde-tid">{r.trigger_kind === 'interval' ? 'interval' : 'tidsplan'}</span>
            </div>
          ))}
          <button type="button" className="arbejde-se-alle" onClick={() => onDetalje('planlagt')}>Planlagte opgaver →</button>
        </FoldeSektion>

        <FoldeSektion id="leverancer" icon={<Package size={16} />} title="Seneste leverancer"
          count={leverancer ? String(leverancer.length) : UKENDT}
          resume={!isOwner ? 'Kun for ejeren' : resume(f.sideopgaver,
            leverancer?.[0] ? `Seneste: ${leverancer[0].title}` : 'Ingen fuldførte sideopgaver')}>
          {leverancer?.slice(0, 10).map((s) => (
            <div key={s.side_task_id} className="arbejde-raekke">
              <span className="arbejde-raekke-linje">{s.title}</span>
              <span className="arbejde-tid">{s.resolved_at && Date.parse(s.resolved_at) ? dato(s.resolved_at) : ''}</span>
            </div>
          ))}
          {isOwner && <button type="button" className="arbejde-se-alle" onClick={onSeLeverancer}>Se alle →</button>}
        </FoldeSektion>
      </div>
    </ArbejdePage>
  )
}
