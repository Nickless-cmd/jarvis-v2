import { useCallback, useEffect, useRef, useState } from 'react'
import { Square, Trash2, ChevronRight, ChevronDown, X, Play, Maximize2, Minimize2 } from 'lucide-react'
import {
  listJobs, stopJob, pauseJob, resumeJob, removeJob, varighed, kildeNavn,
  type BackgroundJob,
} from '../../lib/jobsApi'
import { startJobsStream } from '../../lib/jobsStream'
import { applyJobEvent, emptyLiveJobs, fromSnapshot, jobKey } from '../../lib/liveJobs'
import { removeProcess } from '../../lib/processesApi'
import { apiFetch, type ApiConfig } from '../../lib/api'
import {
  getKontraktOverblik, kontraktStop, kvitterKontrakt,
  type ContractAgentRow, type ContractOverview,
} from '../../lib/agentContractApi'
import { listRoutines, routineAction, rutineTitel, type Routine } from '../../lib/routinesApi'
import type { AgentReference } from '../../lib/environmentEvidence'
import { AgentJobRows } from './AgentJobRows'

type WakeupItem = {
  wakeup_id: string
  prompt: string
  status: string
  session_id?: string | null
  fire_at?: string | null
  scheduled_for?: string | null
}
type SchedulingSnapshot = {
  wakeups?: { pending?: WakeupItem[]; fired?: WakeupItem[]; consumed?: WakeupItem[] }
}

function nextInText(iso?: string | null): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (!Number.isFinite(t)) return ''
  const diffMin = Math.round((t - Date.now()) / 60_000)
  if (diffMin <= 0) return 'Nu'
  if (diffMin < 60) return `Next ${diffMin}m`
  const h = Math.floor(diffMin / 60)
  const m = diffMin % 60
  return m > 0 ? `Next ${h}h ${m}m` : `Next ${h}h`
}

function routineScheduleLabel(r: Routine): string {
  const cron = typeof r.trigger_config?.['cron'] === 'string' ? r.trigger_config['cron'] : ''
  const every = typeof r.trigger_config?.['interval_minutes'] === 'number'
    ? `Every ${r.trigger_config['interval_minutes']}m`
    : ''
  if (cron) return `Schedule  ${cron}`
  if (every) return every
  return r.trigger_kind
}

function sessionFromRoutine(r: Routine): string {
  for (const felt of [r.trigger_config, r.delivery_policy, r.inbox_policy]) {
    const id = felt?.['session_id']
    if (typeof id === 'string' && id.trim()) return id.trim()
  }
  return `routine-${r.routine_id}`
}

function JobOutput({ job }: { job: BackgroundJob }) {
  const pre = useRef<HTMLPreElement>(null)
  const [follow, setFollow] = useState(true)
  const [newOutput, setNewOutput] = useState(false)
  const text = job.liveOutput || (job.error && job.status !== 'running'
    ? job.error : 'Kører stadig · intet output endnu')

  useEffect(() => {
    const node = pre.current
    if (!node) return
    if (follow) {
      node.scrollTop = node.scrollHeight
      setNewOutput(false)
    } else if (job.liveOutput) {
      setNewOutput(true)
    }
  }, [job.liveOutput, follow])

  return (
    <div className="jobs-output-wrap">
      {job.liveOutputTruncated && <div className="jobs-output-note">Ældre output er klippet</div>}
      {job.error && job.status !== 'running' && (
        <div className="jobs-output-error">{job.error}</div>
      )}
      <pre
        ref={pre} className="jobs-output" tabIndex={0}
        onScroll={(event) => {
          const node = event.currentTarget
          setFollow(node.scrollHeight - node.scrollTop - node.clientHeight < 12)
        }}
      >{text}</pre>
      {newOutput && (
        <button type="button" className="jobs-nyt-output" onClick={() => setFollow(true)}>
          Nyt output
        </button>
      )}
    </div>
  )
}

/**
 * Kørende baggrundsjob — formen er Claude Codes egen «Background tasks».
 *
 * TO RETTELSER 16/9-2026 (Bjørn: «undersøg hvornår han kører baggrundsjobs
 * både på min maskine og sin egen — hvorfor de ikk bliver vist overhovedet»):
 *
 *  1. KILDEN VAR FORKERT. Panelet hentede `/api/processes`, som kun kender
 *     serverens supervisor. Alt Jarvis satte i gang på Bjørns EGEN maskine
 *     (`operator_run_in_background`, filer i /tmp/jarvis-bg/) fandtes aldrig i
 *     den liste. `/api/jobs` samler begge kilder og har eksisteret siden
 *     12/9 — med pause, resume og stop. Ingen klient kaldte den.
 *
 *  2. EN DØD BRO ER IKKE EN TOM LISTE. `bridge_ok: false` betyder at vi ikke
 *     VED hvad der kører på hans maskine. Panelet siger det nu, i stedet for
 *     at vise en tom «Kører»-liste der ligner ro.
 *
 * Panelet henter kun mens det er ÅBENT. En poll bag et lukket panel er ren
 * omkostning, og poll-omkostning har kostet os afbrudte streams før.
 */
export function JobsPanel({
  config,
  onClose,
  isOwner,
  onCount,
  fuld = false,
  onFuld,
  onOpenAgent,
  sessionId,
}: {
  config?: ApiConfig
  onClose: () => void
  isOwner?: boolean
  /** Fuld visning — ruden fylder hele fladen i stedet for sin halvdel. */
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  /** Melder antal koerende op, saa taelleren paa ikonet og listen ikke kan staa
   *  side om side og vaere uenige. */
  onCount?: (n: number) => void
  /** Klik på en agentrække åbner AgentInspector (samme som Miljø-feltet). */
  onOpenAgent?: (agent: AgentReference) => void
  /** Samtalen panelet hører til (8/10-2026). Uden den viste panelet HELE
   *  maskinens arbejde, så en anden samtales builds stod her som ens egne.
   *  Bjørn: «baggrundsjobs panel i desk skal osse være sessions bestemt». */
  sessionId?: string | null
}) {
  const [liveJobs, setLiveJobs] = useState(emptyLiveJobs)
  // Kontrakt-projektionen (G): agentrun fra DB, uafhængigt af /api/jobs og af klientbroen.
  const [kontrakt, setKontrakt] = useState<ContractOverview | null>(null)
  const [kontraktFejl, setKontraktFejl] = useState(false)
  const [rutiner, setRutiner] = useState<Routine[]>([])
  const [wakeups, setWakeups] = useState<WakeupItem[]>([])
  const [broOk, setBroOk] = useState(true)
  // Job der ikke kan henføres til en samtale: maskinens egne services, åbne
  // shells, operatørens filer. De vises i alle samtaler — men et panel der
  // kun viste dem ville se ud som om samtalen ejede dem.
  const [uspecificeret, setUspecificeret] = useState(0)
  const [fejl, setFejl] = useState('')
  const [streamFejl, setStreamFejl] = useState('')
  // Egen tilstand, IKKE `fejl`. En besked lagt i fejl-feltet blev slettet et
  // oejeblik senere af den naeste hentning (som rydder fejl ved succes), saa
  // forklaringen paa hvad der ikke kunne ryddes naaede aldrig skaermen.
  const [besked, setBesked] = useState('')
  const [faerdigeAabne, setFaerdigeAabne] = useState(false)
  const [aabneJobs, setAabneJobs] = useState<Set<string>>(() => new Set())
  const [travl, setTravl] = useState('')

  // Hvert opslag gaar over broen til Bjoerns maskine og koerer en kommando
  // dér. Uden denne vagt ville en langsom bro give overlappende kald: panelet
  // poller hvert 10. sekund uanset om det forrige svar er kommet, og saa staar
  // der to-tre kald i koe paa hans maskine for ét aabent panel.
  const undervejs = useRef(false)

  // Live ur (12/10-2026, Bjørn: «tiden skal opdateres korrekt istedet for den
  // kun opdatere hvert 10. sekund»). Serveren melder `sekunder`, men kun når
  // der kommer et snapshot — altså hvert tiende sekund. Panelet ankrer derfor
  // hvert NYT sekundtal fra serveren til det øjeblik det ankom, og tæller selv
  // videre derfra. To ure der hver for sig opfinder tiden ville drive fra
  // hinanden; her flyttes ankeret kun når SERVEREN siger et nyt tal.
  const [tik, setTik] = useState(0)
  const anker = useRef<Record<string, { sek: number; ved: number }>>({})

  const hent = useCallback(() => {
    if (!config || undervejs.current) return
    undervejs.current = true
    // To uafhængige kilder: en fejl i den ene må ikke tømme den anden. En fejlet kontrakt-hentning er IKKE en
    // tom agentliste — det siges højt nedenfor.
    const jobsKald = listJobs(config, true, sessionId)
      .then((svar) => {
        setLiveJobs((old) => fromSnapshot(svar, old.cursor, old))
        setBroOk(svar.bridge_ok); setFejl('')
        setUspecificeret(svar.uspecificeret ?? 0)
      })
      .catch(() => setFejl('kunne ikke hente jobs'))
    const kontraktKald = getKontraktOverblik(config, 'panel', sessionId ?? '')
      .then((svar) => { setKontrakt(svar); setKontraktFejl(false) })
      .catch(() => setKontraktFejl(true))
    // Rutiner og wakeups må aldrig blokere `undervejs`-låsen for jobs/kontrakt-pollet.
    void Promise.resolve()
      .then(() => listRoutines(config))
      .then((list) => {
        const arr = Array.isArray(list) ? list : []
        setRutiner(arr.filter((r) => r.status === 'active' && (!sessionId || sessionFromRoutine(r) === sessionId || r.trigger_kind === 'schedule' || r.trigger_kind === 'interval')))
      })
      .catch(() => { /* sekundær kilde */ })
    void Promise.resolve()
      .then(() => apiFetch<SchedulingSnapshot>(config, '/api/scheduling/state'))
      .then((st) => {
        const pending = st?.wakeups?.pending ?? []
        setWakeups(sessionId ? pending.filter((w) => !w.session_id || w.session_id === sessionId) : pending)
      })
      .catch(() => { /* sekundær kilde */ })
    void Promise.all([jobsKald, kontraktKald]).finally(() => { undervejs.current = false })
  }, [config, sessionId])

  useEffect(() => {
    hent()
    if (!config) return
    const stream = startJobsStream(config, {
      sessionId,
      onEvent: (event) => {
        setLiveJobs((old) => applyJobEvent(old, event))
        if (event.type === 'source_status') setBroOk(event.payload?.healthy !== false)
        if (event.type === 'snapshot') {
          setBroOk(event.bridge_ok !== false)
          setUspecificeret(event.uspecificeret ?? 0)
        }
        // Ingen `hent()` her: den ville overskrive det streamede forløb med et
        // frisk snapshot, så et `job_finished` der lige er ankommet forsvandt
        // igen. Kontrakten og fejl-posterne hentes af intervallet nedenfor —
        // én mekanisme, ikke to der kæmper om samme tilstand.
        // 12/10-2026 (Bjørn): auto-ekspanderingen af «Færdige» ved en fejl er
        // FJERNET. Den foldede sektionen ud af sig selv midt i læsningen og
        // foldede aldrig selv sammen igen — brugerens valg tabte til maskinens.
        // En fejl skal stadig ses: antallet står nu på selve hovedet
        // (`fejledeAntal`), så signalet er der uden at rykke UI'et.
      },
      onError: () => {
        setStreamFejl('Live jobstrøm afbrudt — viser seneste øjebliksbillede.')
        hent()
      },
    })
    const synlig = () => { if (!document.hidden) hent() }
    document.addEventListener('visibilitychange', synlig)
    return () => {
      document.removeEventListener('visibilitychange', synlig)
      stream.abort()
    }
  }, [config, hent, sessionId])

  const jobs = liveJobs.order
    .map((key) => liveJobs.byKey[key])
    .filter((job): job is BackgroundJob => job !== undefined)

  // En kontrakt-agent står i registeret og dermed også som «scout» i /api/jobs. Rækken kommer fra kontrakten
  // (rigere og med styring); duplikatet fra jobs-listen fjernes, så ét run ikke står to gange.
  const kontraktIds = new Set((kontrakt?.agents ?? []).map((a) => a.agent_id))
  const alleJobs = jobs.filter((j) => !(j.kilde === 'agent' && kontraktIds.has(j.id)))
  const koerende = alleJobs.filter((j) => j.status === 'running' || j.status === 'paused')
  const faerdige = alleJobs.filter((j) => j.status !== 'running' && j.status !== 'paused')
  const agentRaekker = kontrakt?.agents ?? []
  // To lister, to tal: det der KØRER/venter af sig selv, og det der kræver at nogen gør noget.
  const agenterKoerer = agentRaekker.filter((r) => !r.attention)
  const agenterOpmaerksomhed = agentRaekker.filter((r) => r.attention)
  const koererTotal = koerende.length + agenterKoerer.length + rutiner.length + wakeups.length
  // Antallet af færdige med fejl. Det står på «Færdige»-hovedet, så en fejl kan
  // ses uden at sektionen folder ud af sig selv (12/10-2026).
  const fejledeAntal = faerdige.filter(
    (j) => (typeof j.exit_code === 'number' && j.exit_code !== 0) || Boolean(j.error),
  ).length
  // Færdige der skal være SYNLIGE: hele listen når sektionen er åben, ellers
  // kun dem brugeren selv har foldet output ud på.
  const synligeFaerdige = faerdige.filter((j) => faerdigeAabne || aabneJobs.has(jobKey(j)))

  useEffect(() => { onCount?.(koererTotal) }, [koererTotal, onCount])

  // Ankeret flyttes KUN når serveren melder et nyt sekundtal for jobbet — ikke
  // ved hvert event. Ellers ville et output-chunk nulstille ankeret til
  // serverens gamle tal, og uret ville hoppe baglæns.
  useEffect(() => {
    const nu = Date.now()
    for (const j of Object.values(liveJobs.byKey)) {
      if (typeof j.sekunder !== 'number') continue
      const k = jobKey(j)
      const a = anker.current[k]
      if (!a || a.sek !== j.sekunder) anker.current[k] = { sek: j.sekunder, ved: nu }
    }
  }, [liveJobs])

  // Sekund-tik mens der kører noget. Uden den stod uret stille mellem snapshots.
  useEffect(() => {
    if (koerende.length === 0) return
    const id = window.setInterval(() => setTik((t) => t + 1), 1000)
    return () => window.clearInterval(id)
  }, [koerende.length])

  // Periodisk re-hent mens panelet er ÅBENT — det er det eneste sted `hent()`
  // kører af sig selv. Komponenten er kun monteret når panelet vises, så dette
  // er ikke en poll bag et lukket panel.
  //
  // Strømmen leverer KUN denne samtales job-events (hub'ens publish-filter
  // kræver `event.session_id === subscriber.session_id`). Kontrakten, agent-
  // kørslerne, fejl-posterne og broens tilstand findes udelukkende i `hent()`.
  // Uden intervallet blev de stående indtil en genåbning — målt 17/11-2026:
  // serveren svarede `bridge_ok: true` mens panelet fortsat skrev «Kan ikke se
  // din maskine», og et nyt kvitteringskrav dukkede først op ved remount.
  // `undervejs`-vagten i `hent()` forhindrer overlappende kald.
  useEffect(() => {
    const id = window.setInterval(hent, 10_000)
    return () => window.clearInterval(id)
  }, [hent])

  const aabnAgent = (r: ContractAgentRow) => onOpenAgent?.({
    agentId: r.agent_id, role: r.role, goal: r.goal, status: r.bucket, dispatchToolUseId: '',
  })
  // Egne handlinger (ikke `handling` nedenfor): serverens forklaring («kontrakten er slukket», «findes ikke for
  // dig») skal frem — ikke et generisk «handlingen mislykkedes».
  const agentHandling = async (r: ContractAgentRow, fn: () => Promise<void>) => {
    setTravl(r.agent_id); setBesked('')
    try { await fn(); hent() } catch (e) {
      setFejl(e instanceof Error && e.message ? e.message : 'handlingen mislykkedes')
    } finally { setTravl('') }
  }
  const stopAgent = (r: ContractAgentRow) => void agentHandling(r, async () => {
    const svar = await kontraktStop(config!, r.agent_id)
    setBesked(svar.receipt.accepted
      ? `Stop anmodet for «${r.goal || r.agent_id}» — ikke bekræftet endnu.` : 'Stop blev afvist.')
  })
  const kvitterAgent = (r: ContractAgentRow) => void agentHandling(r, async () => {
    await kvitterKontrakt(config!, r.assignment_id)
  })

  const handling = async (id: string, fn: () => Promise<void>) => {
    setTravl(id)
    try { await fn(); hent() } catch { setFejl('handlingen mislykkedes') }
    finally { setTravl('') }
  }

  /** Ryd alle færdige.
   *
   *  12/10-2026 (Bjørn: «ret ryd-knappen så den også fjerner jobs på min
   *  maskine»): operatørens shells er FILER i /tmp/jarvis-bg/ på hans egen
   *  maskine. Før kunne de ikke ryddes herfra, og knappen sagde det højt. Nu
   *  går sletningen over broen — samme vej som stop-knappen — så begge kilder
   *  ryddes. Et job der stadig KØRER nægtes af serveren: filerne ER jobbet,
   *  og et `rm` på et levende job ville fjerne pid-filen mens processen kørte
   *  videre uden at kunne stoppes. */
  const rydFaerdige = async () => {
    if (!config) return
    const kanFjernes = faerdige.filter((j) => j.kilde === 'supervisor' || j.kilde === 'operator')
    setTravl('ryd')
    setBesked('')
    try {
      const fejlede: string[] = []
      for (const j of kanFjernes) {
        try {
          if (j.kilde === 'supervisor') await removeProcess(config, j.navn)
          else await removeJob(config, j)
        } catch { fejlede.push(j.navn) }
      }
      // Færdige scout-agenter er rækker i agent-registret, ikke processer —
      // der er intet at slette. De forsvinder af sig selv efter en time.
      const agenter = faerdige.filter((j) => j.kilde === 'agent').length
      setBesked([
        agenter ? `${agenter} scout-agent(er) forsvinder af sig selv efter en time` : '',
        fejlede.length ? `${fejlede.length} kunne ikke ryddes` : '',
      ].filter(Boolean).join(' · '))
      hent()
    } catch {
      setFejl('kunne ikke rydde')
    } finally { setTravl('') }
  }

  /** Sekunder jobbet har kørt — serverens tal plus tiden siden det ankom. */
  const levendeSek = (j: BackgroundJob): number | null => {
    const a = anker.current[jobKey(j)]
    if (!a) return typeof j.sekunder === 'number' ? j.sekunder : null
    void tik // `tik` ER re-renderet; uden den står uret stille mellem snapshots.
    return a.sek + (Date.now() - a.ved) / 1000
  }

  const kort = (j: BackgroundJob, faerdig: boolean) => (
    <li className={`jobs-kort${faerdig ? ' er-faerdig' : ''}`} key={jobKey(j)}>
      <div className="jobs-kort-tekst">
        {/* B (Bjørn 29/9-2026): titlen er hvad jobbet LAVER. Id'et er ude af
            raekken — det staar i tooltip sammen med den tekniske kommando og
            i aria-label, saa to ens job stadig kan skelnes. Formen er CC's:
            titel · type · ur. */}
        <button
          type="button" className="jobs-navn jobs-output-toggle"
          aria-expanded={aabneJobs.has(jobKey(j))}
          aria-label={`${aabneJobs.has(jobKey(j)) ? 'Skjul' : 'Vis'} output for ${j.navn}`}
          title={j.kommando ? `${j.id} · ${j.kommando}` : j.id}
          onClick={() => setAabneJobs((old) => {
            const next = new Set(old)
            if (next.has(jobKey(j))) next.delete(jobKey(j)); else next.add(jobKey(j))
            return next
          })}
        >
          {j.navn}
        </button>
        <span className="jobs-meta">
          {/* Linje 2 som i CC: HVOR den kører + hvor længe. At skelne server
              fra hans egen maskine er hele pointen med den samlede liste. */}
          <span className="jobs-kilde">{kildeNavn(j.kilde)}</span>
          {faerdig ? (
            j.exit_code !== null && j.exit_code !== undefined ? (
              <span className={`jobs-exit${j.exit_code === 0 ? '' : ' er-fejl'}`}>exit {j.exit_code}</span>
            ) : (
              /* `lost` = pid'en er væk UDEN at vi nåede at se en exit-kode,
                 typisk fordi runtime'en blev genstartet under jobbet.
                 «exit ?» ville være et gæt; «mistet» er hvad vi ved. */
              <span className="jobs-exit">{j.status === 'lost' ? 'mistet' : j.status}</span>
            )
          ) : (
            <>
              <span className="jobs-tid">{varighed(levendeSek(j))}</span>
              {j.status === 'paused' && <span className="jobs-exit">pauset</span>}
            </>
          )}
        </span>
        {/* Linje 3 er FJERNET (Bjørn 29/9-2026): CC viser titel · type · ur,
            og kommandoen staar nu i `title` paa titlen ovenfor. Rækken er
            lavere end før, ikke højere. */}
      </div>
      {isOwner && !faerdig && (j.can_pause || j.can_stop !== false) && (
        <div className="jobs-knapper">
          {j.can_pause && (
            <button
              type="button" className="jobs-stop" disabled={travl === j.id}
              title={j.status === 'paused' ? 'Genoptag' : 'Sæt på pause'}
              aria-label={`${j.status === 'paused' ? 'Genoptag' : 'Pause'} ${j.navn} (${j.id})`}
              onClick={() => void handling(j.id, () => (j.status === 'paused'
                ? resumeJob(config!, j) : pauseJob(config!, j)))}
            >
              {j.status === 'paused' ? <Play size={11} /> : <span className="jobs-pause-ikon" />}
            </button>
          )}
          {/* can_stop === false er et VÆRKTØJSKALD inde i et run: der findes
              ingen rute der kan stoppe det uden at rive turen i stykker. Uden
              denne gren fik rækken en stop-knap der så levende ud og gjorde
              ingenting — samme fejlklasse som panelets lukning begik, og den
              blev først opdaget fordi nogen trykkede på den. */}
          {j.can_stop !== false && (
            <button
              type="button" className="jobs-stop" title="Stop jobbet"
              aria-label={`Stop ${j.navn} (${j.id})`} disabled={travl === j.id}
              onClick={() => void handling(j.id, () => stopJob(config!, j))}
            >
              <Square size={12} />
            </button>
          )}
        </div>
      )}
      {aabneJobs.has(jobKey(j)) && <JobOutput job={j} />}
    </li>
  )

  return (
    <aside className="jobs-panel" aria-label="Baggrundsjob">
      <div className="desk-panel-head jobs-head">
        <span className="desk-panel-title">Background tasks</span>
        <div className="desk-panel-actions">
          {isOwner && faerdige.length > 0 && (
            <button
              type="button" className="desk-head-btn jobs-ryd" aria-label="Ryd færdige"
              title="Ryd færdige" disabled={travl === 'ryd'} onClick={() => void rydFaerdige()}
            >
              <Trash2 size={14} />
            </button>
          )}
          {onFuld && (
            <button type="button" className="desk-head-btn jobs-close jobs-fuld" onClick={() => onFuld(!fuld)}
                    aria-label={fuld ? 'Formindsk' : 'Fuld visning'}
                    title={fuld ? 'Formindsk' : 'Fuld visning'}>
              {fuld ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
          )}
          <button type="button" className="desk-head-btn jobs-close" onClick={onClose} aria-label="Luk">
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="jobs-scroll-body">
      {fejl && <div className="jobs-fejl">{fejl}</div>}
      {streamFejl && <div className="jobs-fejl">{streamFejl}</div>}
      {besked && <div className="jobs-besked">{besked}</div>}
      {!broOk && (
        /* Ikke «ingenting kører». Vi kan ikke SE hans maskine lige nu, og de
           to udsagn er stik modsatte. */
        <div className="jobs-fejl">Kan ikke se din maskine lige nu — kun serverens job vises.</div>
      )}

      {kontraktFejl && (
        <div className="jobs-fejl" role="alert">
          Agent-kontrakten kunne ikke hentes — agentlisten er ukendt, ikke tom.
        </div>
      )}
      {kontrakt && !kontrakt.capability.enabled && agentRaekker.length > 0 && (
        <div className="jobs-besked">Agent-kontrakten er slukket for nye opgaver; allerede accepteret arbejde vises stadig.</div>
      )}

      {agenterOpmaerksomhed.length > 0 && (
        <>
          <div className="jobs-section-head ac-opmaerksomhed-hoved" data-testid="ac-opmaerksomhed">
            Kræver opmærksomhed <span className="jobs-count">{agenterOpmaerksomhed.length}</span>
          </div>
          <AgentJobRows rows={agenterOpmaerksomhed} groups={kontrakt?.groups ?? []} busyId={travl}
                        onOpen={aabnAgent} onStop={stopAgent} onAck={kvitterAgent} />
        </>
      )}

      <div className="jobs-section-head">
        Running {koererTotal > 0 && <span className="jobs-count" data-testid="ac-koerer-tal">{koererTotal}</span>}
      </div>
      {koererTotal === 0 ? (
        <div className="jobs-tom">
          {uspecificeret > 0
            /* Samtalen har ingen EGNE job, men maskinen kører. At sige
               «ingenting kører» ville være usandt — og det er præcis den
               forskel panelet findes for at kunne sige. */
            ? `Ingen job i denne samtale. ${uspecificeret} kører på maskinen.`
            : 'Ingenting kører lige nu.'}
        </div>
      ) : (
        <>
          {rutiner.length > 0 && (
            <ul className="jobs-liste">
              {rutiner.map((r) => {
                const nextStr = typeof r.trigger_config?.['next_run_at'] === 'string'
                  ? nextInText(r.trigger_config['next_run_at'])
                  : ''
                return (
                  <li key={`routine:${r.routine_id}`} className="jobs-kort jobs-kort-routine">
                    <div className="jobs-kort-tekst">
                      <div className="jobs-routine-top">
                        <span className="jobs-routine-desc" title={r.instruction || r.name}>{rutineTitel(r)}</span>
                        <div className="jobs-routine-right">
                          {nextStr && <span className="jobs-tid">{nextStr}</span>}
                          {config && (
                            <button
                              type="button"
                              className="jobs-stop jobs-stop-square"
                              title="Stop rutine"
                              aria-label={`Stop ${r.name}`}
                              disabled={travl === r.routine_id}
                              onClick={() => void handling(r.routine_id, async () => {
                                await routineAction(config, r.routine_id, 'pause')
                              })}
                            >
                              <Square size={9} fill="currentColor" strokeWidth={0} />
                            </button>
                          )}
                        </div>
                      </div>
                      <span className="jobs-meta">
                        <span className="jobs-kilde">{routineScheduleLabel(r)}</span>
                      </span>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          {wakeups.length > 0 && (
            <ul className="jobs-liste">
              {wakeups.map((w) => (
                <li key={`wakeup:${w.wakeup_id}`} className="jobs-kort jobs-kort-routine">
                  <div className="jobs-kort-tekst">
                    <div className="jobs-routine-top">
                      <span className="jobs-routine-desc">{w.prompt || 'Planlagt vækning'}</span>
                      <div className="jobs-routine-right">
                        <span className="jobs-tid">{nextInText(w.fire_at || w.scheduled_for)}</span>
                      </div>
                    </div>
                    <span className="jobs-meta">
                      <span className="jobs-kilde">Wakeup · {w.status}</span>
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {agenterKoerer.length > 0 && (
            <AgentJobRows rows={agenterKoerer} groups={kontrakt?.groups ?? []} busyId={travl}
                          onOpen={aabnAgent} onStop={stopAgent} onAck={kvitterAgent} />
          )}
          {koerende.length > 0 && <ul className="jobs-liste">{koerende.map((j) => kort(j, false))}</ul>}
        </>
      )}

      {faerdige.length > 0 && (
        <div className="jobs-faerdige">
          <button
            type="button" className="jobs-faerdige-head" aria-expanded={faerdigeAabne}
            aria-label={`Færdige ${faerdige.length}${fejledeAntal > 0 ? ` · ${fejledeAntal} fejlet` : ''}`}
            onClick={() => setFaerdigeAabne((o) => !o)}
          >
            {faerdigeAabne ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            Finished <span className="jobs-count">{faerdige.length}</span>
            {fejledeAntal > 0 && (
              <>
                <span className="jobs-sep" aria-hidden="true">·</span>
                <span className="jobs-exit er-fejl" title={`${fejledeAntal} færdige med fejl`}>
                  {fejledeAntal} fejlet
                </span>
              </>
            )}
          </button>
        </div>
      )}
      {synligeFaerdige.length > 0 && (
        <ul className="jobs-liste">
          {synligeFaerdige.map((j) => kort(j, true))}
        </ul>
      )}
      </div>
    </aside>
  )
}
