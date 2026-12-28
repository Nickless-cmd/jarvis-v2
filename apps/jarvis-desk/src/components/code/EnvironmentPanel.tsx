import { WorkPlan, type PlanSource } from './WorkPlan'
import { useEnvironmentFolds } from './useEnvironmentFolds'
import { EnvironmentSources } from './EnvironmentSources'
import { RecordedSources } from './RecordedSources'
import type { RecordedSource } from '../../lib/recordedSources'
import type { SourceRequest } from '../../contexts/SourceLibrary'
import type { InspectorTarget } from '../../lib/inspectorTargets'
import { EnvironmentTasks } from './EnvironmentTasks'
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ChevronRight, ChevronDown, Laptop, Folder, GitBranch, Monitor,
  Settings, FileText, Clock, Layers, Maximize2, Minimize2, X, Square,
  Circle, LoaderCircle, CirclePause, CircleAlert, CircleCheck, CircleX, MoreHorizontal,
} from 'lucide-react'
import { BranchVaelger } from './BranchVaelger'
import { EnvironmentMenu } from './EnvironmentMenu'
import { hentKlientVaert, PWA_ETIKET } from '../../lib/vaert'
import { laesArbejdsmapper, mappeNavn } from '../../lib/arbejdsmapper'
import { hentRemoteVisible, saetRemoteVisible } from '../../lib/sessionVisibility'
import { apiFetch, getGitStatus, type GitStatus, type ApiConfig } from '../../lib/api'
import { getReviewAendringer, type ReviewFil } from '../../lib/coworkApi'
import { useContextSummary } from '../../hooks/useContextSummary'
import { ContextSource, EnvironmentContext, type ContextItem } from './EnvironmentContext'
import { getKontraktOverblik, kontraktStop, type ContractAgentRow } from '../../lib/agentContractApi'
import { listJobs, stopJob, varighed, type BackgroundJob } from '../../lib/jobsApi'
import { startJobsStream } from '../../lib/jobsStream'
import { applyJobEvent, emptyLiveJobs, fromSnapshot, jobKey, type LiveJobsState } from '../../lib/liveJobs'
import { listRoutines, routineAction, rutineTitel, type Routine } from '../../lib/routinesApi'
import { useSideTasks } from '../../lib/sideTasksStream'
import type { SideTask } from '../../lib/sideTasksApi'
import type { SideOpgaveHandlinger } from '../chat/SideOpgaveKort'
import { TildelAgentDialog } from './TildelAgentDialog'
import { SideOpgaveDetalje } from './SideOpgaveDetalje'
import { visAendring } from '../../lib/aendringsFokus'
import type {AgentReference, EnvironmentEvidence, SourceEvidence } from '../../lib/environmentEvidence'

type Wakeup = {
  wakeup_id: string
  prompt: string
  status: string
  session_id?: string | null
  fire_at?: string | null
  scheduled_for?: string | null
}
type SchedulingState = {
  wakeups?: { pending?: Wakeup[]; fired?: Wakeup[]; consumed?: Wakeup[] }
}

const SYNLIGE_OUTPUTS = 5
const SYNLIGE_BAGGRUNDSOPGAVER = 4

const I_GANG: string[] = [
  'queued', 'active', 'settling', 'retry_pending',
  'waiting_for_client', 'waiting_for_approval', 'waiting_for_budget',
]

/** Vis kun læsbart filnavn (basename) med pæn midter-forkortelse hvis meget langt. */
function readableFileName(fullPath: string): string {
  const base = fullPath.split('/').pop() || fullPath
  if (base.length <= 34) return base
  return `${base.slice(0, 23)}…${base.slice(-9)}`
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

function sessionFraRutine(rutine: Routine): string {
  for (const felt of [rutine.trigger_config, rutine.delivery_policy, rutine.inbox_policy]) {
    const id = felt?.['session_id']
    if (typeof id === 'string' && id.trim()) return id.trim()
  }
  return `routine-${rutine.routine_id}`
}

/**
 * Miljø — oversigtskolonne i højre dock (1:1 efter referencebillede 01, 02, 03, 09, 10, 11, 12).
 *
 * Fem faste sektioner i hierarkisk rækkefølge:
 *   1. Environment      — arbejdsmiljø, repo, sti, aktiv git-gren, reel forbindelsesstatus
 *   2. Context          — kompakt % + lille pille; udfoldelig fordeling + komprimering
 *   3. Subagenter       — kompakt status sammenfoldet; udfoldelig liste af kørende agenter
 *   4. Outputs          — genererede/ændrede filer med ikoner og læsbare filnavne
 *   5. Background tasks — kompakt status over aktive rutiner/jobs + færdige/fejlede
 *
 * Miljø ejer IKKE de øvrige paneler (Terminal, Ændringer, Browser, Filer, Baggrund).
 */
/** Kort statusord til Tasks-raekken — samme ord som det fulde panel bruger. */
const TASK_STATUS: Record<SideTask['status'], string> = {
  pending: 'aaben', queued: 'i koe', activated: 'aktiveret', running: 'koerer',
  paused: 'pauset', blocked: 'blokeret', failed: 'fejlet',
  completed: 'faerdig', dismissed: 'afvist',
}
function taskStatusTekst(s: SideTask['status']): string { return TASK_STATUS[s] ?? s }

/** Alder i kort form — nok til at se hvad der er gammelt. */
function alderKort(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  if (!Number.isFinite(ms) || ms < 0) return ''
  const min = Math.floor(ms / 60000)
  if (min < 60) return `${min}m`
  const t = Math.floor(min / 60)
  return t < 24 ? `${t}t` : `${Math.floor(t / 24)}d`
}

/** De seks ikon-tilstande. Sideopgaver OG subagenter mapper ind i de samme,
 *  saa en raekke laeses ens uanset hvilken liste den staar i (Bjoern 4/12-2026:
 *  «state ikon lige som tasks sectionen»).
 *
 *  Farven BAERER tilstanden, saa en raekke kan laeses uden at laese et ord:
 *  hvid = intet sker, accent = igang, rav = pauset, roed = blokeret/fejlet,
 *  groen = faerdig. Det laesbare ord bliver som `title`/`aria-label`, saa
 *  farven ikke er den eneste baerer af informationen. */
type StatusTilstand = 'aaben' | 'igang' | 'pauset' | 'fejl' | 'faerdig' | 'afvist'

function StatusIkon({ tilstand, tekst }: { tilstand: StatusTilstand; tekst: string }) {
  const ikon = (() => {
    switch (tilstand) {
      case 'igang': return <LoaderCircle size={12} className="is-igang" />
      case 'pauset': return <CirclePause size={12} className="is-pauset" />
      case 'fejl': return <CircleAlert size={12} className="is-fejl" />
      case 'faerdig': return <CircleCheck size={12} className="is-faerdig" />
      case 'afvist': return <CircleX size={12} className="is-afvist" />
      default: return <Circle size={12} className="is-aaben" />
    }
  })()
  return (
    <span className="miljoe-task-status" title={tekst} aria-label={tekst}>
      {ikon}
    </span>
  )
}

const TASK_TILSTAND: Record<SideTask['status'], StatusTilstand> = {
  pending: 'aaben', queued: 'igang', activated: 'igang', running: 'igang',
  paused: 'pauset', blocked: 'fejl', failed: 'fejl',
  completed: 'faerdig', dismissed: 'afvist',
}

function TaskStatusIkon({ status }: { status: SideTask['status'] }) {
  return <StatusIkon tilstand={TASK_TILSTAND[status] ?? 'aaben'} tekst={taskStatusTekst(status)} />
}

/** En subagents `bucket` er allerede normaliseret af kontrakten, saa den mappes
 *  direkte ind i de samme ikoner som Tasks bruger. */
function AgentStatusIkon({ status }: { status: string }) {
  const tilstand: StatusTilstand =
    I_GANG.includes(status) ? 'igang'
      : status === 'done' ? 'faerdig'
        : status === 'failed' || status === 'timed_out' ? 'fejl'
          : 'aaben'
  const tekst =
    tilstand === 'igang' ? 'koerer'
      : tilstand === 'faerdig' ? 'faerdig'
        : tilstand === 'fejl' ? 'fejlet'
          : status || 'aaben'
  return <StatusIkon tilstand={tilstand} tekst={tekst} />
}

/** 3-punkt-menu i enden af en Tasks-raekke (Bjoern 4/12-2026): «i enden af tasks
 *  er der et play ikon med hvid baggrund det burde vaere en 3 punkt menu med de
 *  muligheder for at starte i samtale eller i nyt workspace lige som de gamle
 *  opgaver de havde flere mulighed».
 *
 *  Valgene er praecis dem `SideOpgaveHandlinger` allerede tilbyder — den gamle
 *  play-knap brugte kun den foerste af dem. «Nyt workspace» er `worktree`, som
 *  kun findes hvor der er et git-arbejdsomraade at lave det i. */
function TaskHandlingsMenu({ t, handlinger, onTildel }: {
  t: SideTask; handlinger: SideOpgaveHandlinger; onTildel?: (t: SideTask) => void
}) {
  const [aaben, setAaben] = useState(false)
  const rod = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!aaben) return
    const luk = (e: MouseEvent) => { if (!rod.current?.contains(e.target as Node)) setAaben(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setAaben(false) }
    document.addEventListener('mousedown', luk)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', luk); document.removeEventListener('keydown', esc) }
  }, [aaben])

  const valg: { navn: string; fn: () => void }[] = [
    { navn: 'Løs i denne samtale', fn: () => { void handlinger.loesHer(t) } },
    { navn: 'Start i ny samtale', fn: () => { void handlinger.startLokalt(t) } },
    ...(handlinger.worktree
      ? [{ navn: 'Start i nyt workspace', fn: () => { void handlinger.worktree?.(t) } }]
      : []),
    { navn: 'Send til baggrunden', fn: () => { void handlinger.baggrund(t) } },
    // «Tildel en agent» lover noget ANDET end de fire ovenfor: de lægger
    // arbejdet på Jarvis, denne lægger det på en agent. Den står derfor sidst
    // og med et ord der ikke kan forveksles med «start».
    //
    // Den kalder PANELETS egen handler, ikke en fra viewet: panelet ejer
    // dialogen og dens tilstand. Gik den gennem `handlinger`, ville viewet
    // skulle kende panelets interne state — og så var koblingen løs igen.
    ...(onTildel
      ? [{ navn: 'Tildel en agent…', fn: () => onTildel(t) }]
      : []),
  ]

  return (
    <div className="miljoe-task-menu-anker" ref={rod}>
      <button
        type="button"
        className="miljoe-task-mere"
        title="Flere valg"
        aria-label={`Flere valg for «${t.title}»`}
        aria-haspopup="menu"
        aria-expanded={aaben}
        onClick={() => setAaben((a) => !a)}
      >
        <MoreHorizontal size={13} />
      </button>
      {aaben && (
        <div className="miljoe-task-menu" role="menu">
          {valg.map((v) => (
            <button
              key={v.navn}
              type="button"
              role="menuitem"
              onClick={() => { setAaben(false); v.fn() }}
            >
              {v.navn}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function EnvironmentPanel({
  config, kind, root, refreshKey = 0, preferenceScope, presentation,
  working, contextAvailable = true,
  sessionId,
  onVaelgWorkspace, onVaelgMappe,
  komprimerVed = 0, kontekstTokens = 0, overheadTokens = 0, modelWindow = 0,
  compacting = false, lastCompactAt = '', onManualCompact,
  gitMissing = false, installingTool = '', onInstallTool,
  planSource, evidence, sourceRequest, onOpenSource, onOpenRecord, onOpenBackground, onOpenAgent, onOpenSideopgaver, sideHandlinger,
  fuld = false, onFuld, onClose,
}: {
  config?: ApiConfig
  preferenceScope?: string
  presentation?: 'code' | 'chat'
  kind: 'container' | 'workstation'
  root: string
  refreshKey?: number
  working: boolean
  contextAvailable?: boolean
  totalTokens?: number
  planSource?: PlanSource
  evidence?: EnvironmentEvidence & { records?: RecordedSource[] }
  sourceRequest?: SourceRequest
  onOpenRecord?: (target: InspectorTarget) => void
  onOpenSideopgaver?: () => void
  /** Kortets start-handlinger (worktree/baggrund/løs her) — flyttet med
   *  visningen 4/12-2026, så de ikke forsvandt sammen med kortet. */
  sideHandlinger?: SideOpgaveHandlinger
  sessionId?: string | null
  hasHistory?: boolean
  isOwner?: boolean
  onVaelgWorkspace?: (valg: { kind: string; root: string }) => void
  onVaelgMappe?: () => Promise<string | null>
  onOpretSideOpgave?: () => void
  onChanged?: () => void
  onOpenAgent?: (agent: AgentReference) => void
  onOpenSource?: (source: SourceEvidence) => void
  onOpenTool?: (tool: unknown) => void
  onOpenBackground?: () => void
  gitMissing?: boolean
  komprimerVed?: number
  kontekstTokens?: number
  overheadTokens?: number
  modelWindow?: number
  compacting?: boolean
  lastCompactAt?: string
  onManualCompact?: () => void
  installingTool?: string
  onInstallTool?: (tool: string) => void
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  onClose?: () => void
}) {
  const [git, setGit] = useState<GitStatus | null>(null)
  /** Remote control (5/12-2026): er DENNE session synlig uden for Desk?
   *  Standard slukket, og tilstanden ligger i databasen — ikke her — så en ny
   *  enhed ikke arver en gammel indstilling. */
  const [delt, setDelt] = useState(false)
  const [deltTravl, setDeltTravl] = useState(false)
  useEffect(() => {
    if (!config || !sessionId) return
    let afbrudt = false
    void hentRemoteVisible(config, sessionId).then((v) => {
      // `null` = kunne ikke afgøres. Så rører vi ikke knappen frem for at
      // påstå at den er slukket.
      if (!afbrudt && v !== null) setDelt(v)
    })
    return () => { afbrudt = true }
  }, [config?.apiBaseUrl, config?.authToken, sessionId, refreshKey])
  const vaelgDelt = useCallback(async () => {
    if (!config || !sessionId || deltTravl) return
    setDeltTravl(true)
    const svar = await saetRemoteVisible(config, sessionId, !delt)
    if (svar !== null) setDelt(svar)
    setDeltTravl(false)
  }, [config, sessionId, delt, deltTravl])
  const [filer, setFiler] = useState<ReviewFil[]>([])
  const [wakeups, setWakeups] = useState<Wakeup[]>([])
  const [rutiner, setRutiner] = useState<Routine[]>([])
  /** Hvilke baggrundsrækker der viser den fulde instruktion. Kompakt som
   *  standard — instruktionen er en hel prompt, ikke en oversigtslinje. */
  /** Opgaven der er ved at blive tildelt en agent. `null` = boksen er lukket. */
  const [tildelOpgave, setTildelOpgave] = useState<SideTask | null>(null)
  /** Rækken der er trykket på. Sat = detalje-boksen er åben (6/12-2026). */
  const [detaljeOpgave, setDetaljeOpgave] = useState<SideTask | null>(null)
  const [udfoldet, setUdfoldet] = useState<Record<string, boolean>>({})
  /** Jobstrømmen — SAMME kilde som det rigtige baggrunds-panel (JobsPanel).
   *  Bjørn 6/12-2026: «baggrunden sektionen skal vises det samme som det
   *  rigtige baggrunden panel streamer». Før pollede panelet /api/jobs hvert
   *  8. sekund, så de to flader kunne vise hver sit øjebliksbillede. */
  const [liveJobs, setLiveJobs] = useState<LiveJobsState>(() => emptyLiveJobs())
  const [agenter, setAgenter] = useState<ContractAgentRow[]>([])

  const { opgaver: sideTasks, fejl: taskError } = useSideTasks(config)
  const aabneSideTasks = useMemo(
    () => (sideTasks ?? []).filter((t) => t.status !== 'completed' && t.status !== 'dismissed'),
    [sideTasks],
  )

  const folds = useEnvironmentFolds(preferenceScope)
  const { read, toggle } = folds
  const summary = useContextSummary(config, contextAvailable ? sessionId : null, refreshKey, read('context'), preferenceScope)
  const [selection, select] = useState<{
    item: ContextItem; measurement: typeof summary.data; library?: SourceRequest
  }>()
  const contextItem = selection && summary.data?.har_data && selection.measurement === summary.data
    && selection.library === sourceRequest ? selection.item : undefined
  /** Subagenter er sammenfoldet som standard — de fylder kun naar nogen
   *  faktisk arbejder, og den foldede linje viser antallet. */
  const subAgenterOpen = read('agents')
  /** Tasks er UDFOLDET som standard: en foldet sektion skjuler netop det
   *  vi flyttede dem ud af chatten for at gøre synligt (4/12-2026). */
  const tasksOpen = read('tasks')
  /** Hvilken baggrundsrække der har et stop i gang — knappen lukkes mens
   *  kaldet kører, så et dobbeltklik ikke sender to stop. */
  const [busyId, setBusyId] = useState('')
  const [dismissed, dismiss] = useState<SourceRequest>()
  const outputsOpen = read('outputs') || !!contextItem || (!!sourceRequest && sourceRequest !== dismissed)
  /** Background tasks foldet sammen som standard? Samme form som de fire
   * andre sektioner (Bjørn 5/12-2026): pilen skal vaere synlig i BEGGE
   * tilstande, ellers ser sektionen ikke ud som om den kan foldes. */
  const bgOpen = read('jobs')
  /** Rutiner har sin EGEN fold-sektion (Bjørn 6/12-2026): «rutiner bør have sin
   *  egen fold sektion». De lå før blandet ind i Background tasks sammen med
   *  wakeups og jobs, så en rutine og et job stod som samme slags række. */
  const rutinerOpen = read('routines')
  /** Klientens eget maskinnavn. PWA kan ikke læse værtsnavnet og viser derfor
   *  «Denne enhed» (Bjørn 5/12-2026). */
  const [vaert, setVaert] = useState(PWA_ETIKET)
  const [menuAaben, setMenuAaben] = useState(false)
  const [stiAaben, setStiAaben] = useState(false)
  const [mapper, setMapper] = useState<string[]>(() => laesArbejdsmapper())

  // Reel forbindelsesstatus blev tidligere vist som en blå prik foran
  // Remote Control-knappen. Den er fjernet 5/12-2026: prikken var et
  // ping-ikke-et-delingssvar, og den stod netop der hvor knappen nu selv
  // bærer betydningen (Bjørn: «farve står før knappen»).

  useEffect(() => {
    let afbrudt = false
    void hentKlientVaert(PWA_ETIKET).then((navn) => { if (!afbrudt) setVaert(navn) })
    return () => { afbrudt = true }
  }, [])

  // Mapperne i sti-udfoldningen: historikken plus den aktive, så den altid står der.
  useEffect(() => {
    const set = new Set(laesArbejdsmapper())
    if (root && root !== 'repo') set.add(root)
    setMapper(Array.from(set))
  }, [root])

  useEffect(() => {
    if (!config || !root) return
    let cancelled = false
    Promise.resolve()
      .then(() => getGitStatus(config, kind, root))
      .then((g) => { if (!cancelled) setGit(g) })
      .catch(() => { if (!cancelled) setGit(null) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, root, refreshKey, working, config?.apiBaseUrl, config?.authToken])

  useEffect(() => {
    if (!config) return
    let cancelled = false
    Promise.resolve()
      .then(() => getReviewAendringer(config, false, kind === 'workstation' ? 'maskine' : 'server', kind === 'workstation' ? root : ''))
      .then((d) => { if (!cancelled) setFiler(d?.files ?? []) })
      .catch(() => { if (!cancelled) setFiler([]) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, kind, root, refreshKey])

  // Samme autoritative baggrundsdata som JobsPanel (jobs + agenter + rutiner + wakeups).
  const opdaterBaggrund = useRef<(() => void) | null>(null)
  useEffect(() => {
    setLiveJobs(emptyLiveJobs())
    setAgenter([])
    setRutiner([])
    setWakeups([])
    if (!config) return
    let cancelled = false
    let request = 0
    let latestJobs = 0
    let latestPanel = 0
    const hentBaggrund = () => {
      const current = ++request
      // Et ældre HTTP-svar må ikke genåbne et job, som strømmen har afsluttet.
      // Hent jobs uafhængigt af langsomme rutiner og andre paneler.
      void Promise.resolve().then(() => listJobs(config, true, sessionId)).then((result) => {
        if (cancelled || current <= latestJobs) return
        latestJobs = current
        setLiveJobs((old) => fromSnapshot(result, old.cursor, old))
      }, () => { /* Behold sidste kendte status. */ })
      void Promise.allSettled([
        Promise.resolve().then(() => getKontraktOverblik(config, 'panel')),
        Promise.resolve().then(() => listRoutines(config)),
        Promise.resolve().then(() => apiFetch<SchedulingState>(config, '/api/scheduling/state')),
      ]).then(([kontraktRes, rutineRes, schedRes]) => {
        if (cancelled || current <= latestPanel) return
        latestPanel = current
        if (kontraktRes.status === 'fulfilled') setAgenter(kontraktRes.value?.agents ?? [])
        if (rutineRes.status === 'fulfilled') {
          const allR = Array.isArray(rutineRes.value) ? rutineRes.value : []
          setRutiner(allR.filter((r) => r.status === 'active' && (!sessionId || sessionFraRutine(r) === sessionId || r.trigger_kind === 'schedule' || r.trigger_kind === 'interval')))
        }
        if (schedRes.status === 'fulfilled') {
          const pending = schedRes.value?.wakeups?.pending ?? []
          setWakeups(sessionId ? pending.filter((w) => !w.session_id || w.session_id === sessionId) : pending)
        }
      })
    }
    opdaterBaggrund.current = hentBaggrund
    hentBaggrund()
    const id = window.setInterval(() => { if (!document.hidden) hentBaggrund() }, 8000)
    const stream = startJobsStream(config, {
      sessionId,
      onEvent: (event) => {
        if (cancelled || event.type === 'heartbeat') return
        if (event.type === 'snapshot' || event.type.startsWith('job_')) latestJobs = request
        setLiveJobs((old) => applyJobEvent(old, event))
      },
      onError: () => { /* snapshot-pollingen dækker hullet */ },
    })
    return () => {
      cancelled = true
      opdaterBaggrund.current = null
      window.clearInterval(id)
      stream.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  // Kilder fra samtalens evidens (bevares så kilde-inspectoren virker 100%).
  const kilder = evidence?.sources ?? []
  const records = evidence?.records ?? []
  const sourceCount = filer.length + kilder.length + records.length + (contextItem ? 1 : 0)

  // Job-rækkerne kommer fra strømmen — samme reduktion som JobsPanel bruger.
  const jobs = useMemo(
    () => liveJobs.order
      .map((k) => liveJobs.byKey[k])
      .filter((j): j is BackgroundJob => j !== undefined),
    [liveJobs],
  )

  // Baggrundsstatus — samme optælling som JobsPanel.
  const kontraktIds = useMemo(() => new Set(agenter.map((a) => a.agent_id)), [agenter])
  const dedupJobs = useMemo(
    () => jobs.filter((j) => !(j.kilde === 'agent' && kontraktIds.has(j.id))),
    [jobs, kontraktIds],
  )
  const koerendeJobs = dedupJobs.filter((j) => j.status === 'running' || j.status === 'paused')
  const faerdigeJobs = dedupJobs.filter((j) => j.status !== 'running' && j.status !== 'paused')
  const aktiveAgenter = agenter.filter((r) => I_GANG.includes(r.bucket))
  // Kørende subagenter — samme kilde som baggrundslisten, så de to aldrig kan
  // vise hver sin sandhed om hvem der arbejder. Fejlede hænger med: en agent
  // der ikke løste sin opgave skal kunne ses (samme dom som `agentSynlighed`).
  const subAgenter = useMemo(
    () => [
      ...aktiveAgenter,
      ...agenter.filter((a) => a.bucket === 'failed' || a.bucket === 'timed_out'),
    ],
    [aktiveAgenter, agenter],
  )
  const faerdigeAgenter = agenter.filter((r) => r.bucket === 'done').length
  const fejledeAgenter = agenter.filter((r) => r.bucket === 'failed' || r.bucket === 'timed_out').length
  const fejledeJobs = faerdigeJobs.filter((j) => (typeof j.exit_code === 'number' && j.exit_code !== 0) || Boolean(j.error)).length

  const totalFinished = faerdigeJobs.length + faerdigeAgenter
  const totalFailed = fejledeJobs + fejledeAgenter

  // Tæl alle rækker efter deduplikering. Begræns kun selve forhåndsvisningen.
  const activeBgItems = useMemo(() => {
    const items: Array<{
      id: string
      title: string
      meta?: string
      status?: string
      detail?: string
      onStop?: () => Promise<void>
    }> = []
    for (const w of wakeups) {
      items.push({
        id: `wakeup:${w.wakeup_id}`,
        title: w.prompt || 'Planlagt vækning',
        meta: nextInText(w.fire_at || w.scheduled_for),
      })
    }
    for (const j of koerendeJobs) {
      items.push({
        id: `job:${jobKey(j)}`,
        title: j.navn,
        status: j.status === 'paused' ? 'På pause' : undefined,
        meta: typeof j.sekunder === 'number' ? varighed(j.sekunder) : undefined,
        onStop: config && j.can_stop !== false ? async () => { await stopJob(config, j) } : undefined,
      })
    }
    for (const a of aktiveAgenter) {
      items.push({
        id: `agent:${a.agent_id}`,
        title: a.goal || a.role || a.agent_id,
        onStop: config ? async () => { await kontraktStop(config, a.agent_id) } : undefined,
      })
    }
    return items
  }, [wakeups, koerendeJobs, aktiveAgenter, config])

  const repoDisplay = git?.repo && git.repo !== 'repo' ? git.repo : 'jarvis-v2'
  const pathDisplay = kind === 'workstation' ? root : (root === 'repo' ? '/media/projects' : root)
  // Top-dir udledes af STIEN, ikke af git-svaret — ellers skifter navnet når git
  // ikke svarer. Kender vi mappen kun som «repo», bruges git-repoets navn.
  const topDir = root && root !== 'repo' ? (mappeNavn(root) || repoDisplay) : repoDisplay
  const alleFiler = read('allChangedFiles')
  const alleJob = read('allBackground')
  const visteFiler = alleFiler ? filer : filer.slice(0, SYNLIGE_OUTPUTS)
  const visteJob = alleJob ? activeBgItems : activeBgItems.slice(0, SYNLIGE_BAGGRUNDSOPGAVER)

  const sections = {
    context: (
      <EnvironmentContext summary={summary} folds={folds}
        onSelect={item => {
          dismiss(sourceRequest)
          select({ item, measurement: summary.data, library: sourceRequest })
        }}
        komprimerVed={komprimerVed} kontekstTokens={kontekstTokens} overheadTokens={overheadTokens}
        modelWindow={modelWindow} compacting={compacting} onManualCompact={onManualCompact}
        lastCompactAt={lastCompactAt} />
    ),
    agents: (subAgenter.length > 0) && (
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={subAgenterOpen}
          onClick={() => toggle('agents')}
        >
          <span className="miljoe-navn">Subagenter</span>
          {subAgenterOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!subAgenterOpen && (
            <span className="miljoe-vaerdi">
              {subAgenter.length === 0 ? '—' : `${subAgenter.length} aktiv${subAgenter.length === 1 ? '' : 'e'}`}
            </span>
          )}
        </button>

        {subAgenterOpen && (
          <div className="miljoe-task-body">
            {subAgenter.length === 0 ? (
              <div className="miljoe-muted miljoe-tom">Ingen kørende agenter</div>
            ) : (
              <ul className="miljoe-task-list">
                {subAgenter.map((a) => {
                  // Klik aabner agentens eget panel i hoejre side. Uden klik var
                  // `onOpenAgent` en DOED prop: CodeView OG ChatView sendte den
                  // ind, men ingen raekke kaldte den — en koerende agent kunne
                  // ses i listen, men aldrig foelges. (5/12-2026)
                  const reference: AgentReference = {
                    agentId: a.agent_id,
                    role: a.role,
                    goal: a.goal,
                    status: a.lifecycle_status,
                    dispatchToolUseId: a.run_id,
                  }
                  return (
                    <li key={a.agent_id} className="miljoe-task-row">
                      <AgentStatusIkon status={a.bucket} />
                      {onOpenAgent ? (
                        <button
                          type="button"
                          className="miljoe-task-title miljoe-agent-aabn"
                          title={a.goal || a.role}
                          onClick={() => onOpenAgent(reference)}
                        >
                          {a.goal || a.role || a.agent_id}
                        </button>
                      ) : (
                        <span className="miljoe-task-title" title={a.goal || a.role}>
                          {a.goal || a.role || a.agent_id}
                        </span>
                      )}
                      <span className="miljoe-task-alder">{a.role}</span>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        )}
      </section>
    ),
    tasks: (sideTasks === null || Boolean(taskError) || aabneSideTasks.length > 0) && (
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={tasksOpen}
          onClick={() => toggle('tasks')}
        >
          <span className="miljoe-navn">Tasks</span>
          {tasksOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {aabneSideTasks.length > 0 && (
            <span className="jobs-count miljoe-task-badge">{aabneSideTasks.length}</span>
          )}
        </button>

        {tasksOpen && (
          <div className="miljoe-task-body">
            {sideTasks === null && !taskError ? <span role="status">Henter opgaver…</span> : <EnvironmentTasks tasks={aabneSideTasks}
              preferenceScope={preferenceScope} onOpenAll={onOpenSideopgaver}
              stale={Boolean(taskError)} renderRow={(t) => (
                  <li key={t.side_task_id} className="miljoe-task-row">
                    <TaskStatusIkon status={t.status} />
                    {/* Rækken var død: et tryk på titlen gjorde intet, og den
                        eneste vej til opgaven var at gætte at den lå bag «⋯».
                        Bjørn 6/12-2026: «Jeg kan stadig ikk trykke på en side
                        opgave i tasks sektionen? Intet kommer frem?» */}
                    <button
                      type="button"
                      className="miljoe-task-title miljoe-task-aabn"
                      title={t.tldr || t.title}
                      onClick={() => setDetaljeOpgave(t)}
                    >
                      {t.title}
                    </button>
                    <span className="miljoe-task-alder">{alderKort(t.created_at)}</span>
                    {sideHandlinger && (
            <TaskHandlingsMenu
              t={t}
              handlinger={sideHandlinger}
              onTildel={config ? setTildelOpgave : undefined}
            />
          )}
                  </li>
              )} />}
          </div>
        )}
      </section>
    ),
    sources: sourceCount > 0 && (
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={outputsOpen}
          onClick={() => {
            dismiss(sourceRequest)
            select(undefined)
            if (read('outputs') === outputsOpen) toggle('outputs')
          }}
        >
          <span className="miljoe-navn">Kilder</span>
          {outputsOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!outputsOpen && (
            <span className="miljoe-vaerdi">{sourceCount}</span>
          )}
        </button>

        {contextItem && <ContextSource key={JSON.stringify([contextItem.kind, contextItem.name])}
          item={contextItem} stale={summary.stale || summary.loading} />}
        {outputsOpen && (
          visteFiler.length > 0 ? (
            <ul className="miljoe-filer">
              {visteFiler.map((f) => (
                <li key={f.path}>
                  <button
                    type="button"
                    className="miljoe-fil-btn"
                    title={f.path}
                    onClick={() => visAendring(f.path)}
                  >
                    <FileText size={14} className="miljoe-row-icon" aria-hidden="true" />
                    <span className="miljoe-filnavn">{readableFileName(f.path)}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            null
          )
        )}

        {outputsOpen && filer.length > SYNLIGE_OUTPUTS && (
          <button type="button" className="miljoe-show-more" aria-expanded={alleFiler}
            onClick={() => toggle('allChangedFiles')}>
            {alleFiler ? 'Vis færre ændrede filer' : `Vis alle ${filer.length} ændrede filer`}
          </button>
        )}
        {outputsOpen && records.length > 0 && <RecordedSources records={records} draft={planSource?.draft} open={onOpenRecord}
          request={sourceRequest?.kind === 'record' && sourceRequest !== dismissed ? sourceRequest : undefined} />}
        {outputsOpen && kilder.length > 0 && <EnvironmentSources sources={kilder} open={onOpenSource} preferenceScope={preferenceScope}
          request={sourceRequest?.kind === 'web' && sourceRequest !== dismissed ? sourceRequest : undefined} />}
      </section>
    ),
    routines: (rutiner.length > 0) && (
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={rutinerOpen}
          onClick={() => toggle('routines')}
        >
          <span className="miljoe-navn">Rutiner</span>
          {rutinerOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!rutinerOpen && (
            <span className="miljoe-vaerdi">{rutiner.length === 0 ? '—' : rutiner.length}</span>
          )}
        </button>

        {rutinerOpen && (
          <div className="miljoe-task-body">
            {rutiner.length === 0 ? (
              <div className="miljoe-muted miljoe-tom">Ingen aktive rutiner</div>
            ) : (
              <ul className="miljoe-task-list">
                {rutiner.map((r) => (
                  <li key={r.routine_id} className="miljoe-task-row">
                    <Clock size={14} className="miljoe-row-icon" aria-hidden="true" />
                    <span className="miljoe-task-title" title={r.instruction || rutineTitel(r)}>
                      {rutineTitel(r)}
                    </span>
                    <span className="miljoe-task-alder">
                      {typeof r.trigger_config?.['next_run_at'] === 'string'
                        ? nextInText(r.trigger_config['next_run_at'])
                        : ''}
                    </span>
                    {config && (
                      <button
                        type="button"
                        className="miljoe-bg-stop"
                        aria-label={`Pause ${rutineTitel(r)}`}
                        title="Sæt på pause"
                        onClick={() => {
                          void routineAction(config, r.routine_id, 'pause').finally(() => opdaterBaggrund.current?.())
                        }}
                      >
                        <CirclePause size={11} />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>
    ),
    jobs: (activeBgItems.length > 0 || totalFailed > 0 || Boolean(onOpenBackground)) && (
      <section className="miljoe-sec">
        <div className="miljoe-sec-head">
          <button
            type="button"
            className="miljoe-sec-toggle"
            aria-expanded={bgOpen}
            onClick={() => toggle('jobs')}
          >
            <span className="miljoe-navn">Background tasks</span>
            {bgOpen
              ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
              : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
            {!bgOpen && activeBgItems.length > 0 && (
              <span className="miljoe-vaerdi">{activeBgItems.length}</span>
            )}
          </button>
          {onOpenBackground && (
            <button type="button" className="miljoe-bg-headbtn" onClick={onOpenBackground}>
              Aabn
            </button>
          )}
        </div>

        {bgOpen && (
        <div className="miljoe-bg-rows">
          {visteJob.map((item) => {
            const aaben = Boolean(udfoldet[item.id])
            return (
              <div key={item.id} className="miljoe-bg-blok">
                <div className="miljoe-bg-row">
                  <Clock size={14} className="miljoe-row-icon" aria-hidden="true" />
                  <span className="miljoe-bg-title" title={item.title}>{item.title}</span>
                  {item.status && <span className="miljoe-bg-status">{item.status}</span>}
                  {item.meta && <span className="miljoe-bg-meta">{item.meta}</span>}
                  {item.detail && (
                    <button
                      type="button"
                      className="miljoe-bg-expand"
                      aria-expanded={aaben}
                      aria-label={`${aaben ? 'Skjul' : 'Vis'} instruktion for ${item.title}`}
                      title={aaben ? 'Skjul instruktion' : 'Vis instruktion'}
                      onClick={() => setUdfoldet((v) => ({ ...v, [item.id]: !v[item.id] }))}
                    >
                      {aaben ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                    </button>
                  )}
                  {item.onStop && (
                    <button
                      type="button"
                      className="miljoe-bg-stop"
                      aria-label={`Stop ${item.title}`}
                      title="Stop"
                      disabled={busyId === item.id}
                      onClick={() => {
                        setBusyId(item.id)
                        void item.onStop!().finally(() => { setBusyId(''); opdaterBaggrund.current?.() })
                      }}
                    >
                      <Square size={8} fill="currentColor" strokeWidth={0} />
                    </button>
                  )}
                </div>
                {aaben && item.detail && (
                  <p className="miljoe-bg-detail">{item.detail}</p>
                )}
              </div>
            )
          })}

          {activeBgItems.length > SYNLIGE_BAGGRUNDSOPGAVER && (
            <button type="button" className="miljoe-show-more" aria-expanded={alleJob}
              onClick={() => toggle('allBackground')}>
              {alleJob ? 'Vis færre baggrundsopgaver' : `Vis alle ${activeBgItems.length} baggrundsopgaver`}
            </button>
          )}
          <button
            type="button"
            className="miljoe-bg-summary"
            onClick={() => onOpenBackground?.()}
            disabled={!onOpenBackground}
          >
            <Layers size={14} className="miljoe-row-icon" aria-hidden="true" />
            <span className="miljoe-bg-finished">{totalFinished} finished</span>
            {totalFailed > 0 && (
              <span className="miljoe-fejl">{totalFailed} failed</span>
            )}
          </button>
        </div>
        )}
      </section>
    ),
  }
  const order: (keyof typeof sections)[] = presentation === 'chat'
    ? ['sources', 'tasks', 'agents', 'context', 'routines', 'jobs']
    : ['sources', 'context', 'agents', 'tasks', 'routines', 'jobs']

  return (
    <aside className="miljoe" aria-label="Miljø">
      {/* ── 1. Environment ── */}
      <section className="miljoe-sec">
        <div className="miljoe-sec-head">
          <span className="miljoe-head">Environment</span>
          <div className="miljoe-head-actions">
            {onFuld && (
              <button
                type="button"
                className="desk-head-btn"
                onClick={() => onFuld(!fuld)}
                aria-label={fuld ? 'Formindsk' : 'Fuld visning'}
                title={fuld ? 'Formindsk' : 'Fuld visning'}
              >
                {fuld ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
              </button>
            )}
            {onClose && (
              <button type="button" className="desk-head-btn" onClick={onClose} aria-label="Luk miljø" title="Luk">
                <X size={14} />
              </button>
            )}
          </div>
        </div>

        <div className="miljoe-env-rows">
          {/* Linje 1 — maskinen BRUGEREN sidder ved. `git.host` er API-serverens
              (eller bro-værtens) navn og kan ikke bruges her (målt 5/12-2026).
              Gear-ikonet åbner miljø-menuen i BEGGE flader; før var det dødt i
              PWA, hvor der ikke findes en lokal filvælger. */}
          <div className="miljoe-env-row">
            <Laptop size={15} className="miljoe-row-icon" aria-hidden="true" />
            <span className="miljoe-row-primary" title={vaert}>{vaert}</span>
            <button
              type="button"
              className="miljoe-icon-btn"
              aria-label="Environment menu"
              title="Environment"
              onClick={() => setMenuAaben(true)}
            >
              <Settings size={15} />
            </button>
          </div>

          {/* Linje 2 — top-dir + sti. Stien kan trykkes og folder ud til de
              mapper brugeren har valgt. Uden en workspace-vælger (chat-fladen)
              er den ren tekst, så et klik ikke lover noget det ikke gør. */}
          <div className="miljoe-env-row">
            <Folder size={15} className="miljoe-row-icon" aria-hidden="true" />
            {onVaelgWorkspace ? (
              <button
                type="button"
                className="miljoe-sti-knap"
                aria-expanded={stiAaben}
                title={pathDisplay}
                onClick={() => setStiAaben((o) => !o)}
              >
                <span className="miljoe-row-primary">{topDir}</span>
                <span className="miljoe-row-muted">· {pathDisplay}</span>
                <ChevronDown size={12} className={`miljoe-sti-caret${stiAaben ? ' is-aaben' : ''}`} />
              </button>
            ) : (
              <>
                <span className="miljoe-row-primary">{topDir}</span>
                <span className="miljoe-row-muted" title={pathDisplay}>· {pathDisplay}</span>
              </>
            )}
          </div>
          {stiAaben && onVaelgWorkspace && (
            <div className="miljoe-sti-pop">
              <div className="miljoe-sti-overskrift">Folders</div>
              {mapper.length === 0 && <div className="miljoe-sti-tom">No folders yet</div>}
              {mapper.map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`miljoe-sti-valg${m === root ? ' is-aktiv' : ''}`}
                  title={m}
                  onClick={() => { onVaelgWorkspace?.({ kind: 'workstation', root: m }); setStiAaben(false) }}
                >
                  {m}
                </button>
              ))}
              {onVaelgMappe && (
                <button
                  type="button"
                  className="miljoe-sti-valg is-ny"
                  onClick={() => {
                    void (async () => {
                      const p = await onVaelgMappe()
                      if (p) { onVaelgWorkspace?.({ kind: 'workstation', root: p }); setStiAaben(false) }
                    })()
                  }}
                >
                  Choose folder…
                </button>
              )}
            </div>
          )}

          {menuAaben && (
            <EnvironmentMenu
              config={config}
              kind={kind}
              root={root}
              vaert={vaert}
              onVaelg={onVaelgWorkspace}
              onVaelgMappe={onVaelgMappe}
              onGemNavn={() => {
                // Navnet ligger nu i browserens lager — læs det tilbage, så
                // første linje skifter uden at panelet skal genindlæses.
                void hentKlientVaert(PWA_ETIKET).then(setVaert)
              }}
              onLuk={() => setMenuAaben(false)}
            />
          )}

          <div className="miljoe-env-row">
            <GitBranch size={15} className="miljoe-row-icon" aria-hidden="true" />
            <div className="miljoe-branch-slot">
              {git?.link && git.link !== 'ok' ? (
                <span className="miljoe-muted">{git.link === 'genforbinder' ? 'Genforbinder…' : 'Broen er nede'}</span>
              ) : git?.is_git ? (
                <BranchVaelger
                  config={config}
                  kind={kind}
                  root={root}
                  aktuel={git.branch}
                  onSkiftet={() => { /* næste refresh henter ny gren */ }}
                />
              ) : (
                <span className="miljoe-muted">{git ? 'Ikke et git-repo' : 'Henter…'}</span>
              )}
            </div>
          </div>

          {config && (
            <div className="miljoe-env-row" title={config.apiBaseUrl}>
              <Monitor size={15} className="miljoe-row-icon" aria-hidden="true" />
              <span className="miljoe-row-primary">Remote Control</span>
              <button
                type="button"
                role="switch"
                aria-checked={delt}
                aria-label="Del denne session med andre klienter"
                title={delt
                  ? 'Sessionen er synlig i PWA og mobil — klik for at skjule den'
                  : 'Kun synlig i Desk — klik for at dele med PWA og mobil'}
                className={`toggle miljoe-remote-toggle${delt ? ' on' : ''}`}
                disabled={!sessionId || deltTravl}
                onClick={() => { void vaelgDelt() }}
              >
                <span className="knob" aria-hidden="true" />
              </button>
            </div>
          )}

          {gitMissing && kind === 'workstation' && (
            <button
              type="button"
              className="miljoe-compact-btn"
              disabled={installingTool === 'git'}
              onClick={() => onInstallTool?.('git')}
            >
              {installingTool === 'git' ? 'Installerer git…' : 'git mangler — installér'}
            </button>
          )}
        </div>
      </section>

      {planSource && <WorkPlan key={planSource.draft.key} source={planSource}
        expanded={read('plan')} toggle={() => toggle('plan')} />}
      {order.map(key => sections[key] && <Fragment key={key}>
        <div className="miljoe-skel" />
        {sections[key]}
      </Fragment>)}
      {detaljeOpgave && (
        <SideOpgaveDetalje
          opgave={detaljeOpgave}
          config={config ?? undefined}
          onClose={() => setDetaljeOpgave(null)}
          onTildel={config ? setTildelOpgave : undefined}
        />
      )}
      {tildelOpgave && config && (
        <TildelAgentDialog
          config={config}
          opgave={tildelOpgave}
          sessionId={sessionId || ''}
          onClose={() => setTildelOpgave(null)}
        />
      )}
    </aside>
  )
}
