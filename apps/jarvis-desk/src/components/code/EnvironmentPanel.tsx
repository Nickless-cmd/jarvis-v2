import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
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
import { getKontekst, getReviewAendringer, type KontekstResume, type ReviewFil } from '../../lib/coworkApi'
import { getKontraktOverblik, kontraktStop, type ContractAgentRow } from '../../lib/agentContractApi'
import { listJobs, stopJob, varighed, type BackgroundJob } from '../../lib/jobsApi'
import { startJobsStream } from '../../lib/jobsStream'
import { applyJobEvent, emptyLiveJobs, fromSnapshot, type LiveJobsState } from '../../lib/liveJobs'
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
const SYNLIGE_KILDER = 4

const I_GANG: string[] = [
  'queued', 'active', 'settling', 'retry_pending',
  'waiting_for_client', 'waiting_for_approval', 'waiting_for_budget',
]

function kontekstProcent(brugt: number, loft: number): number | null {
  if (!loft || loft <= 0) return null
  if (brugt <= 0) return 0
  return Math.min(100, Math.round((brugt / loft) * 100))
}

function fmtTokens(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return '0'
  if (n >= 1_000_000) {
    const m = n / 1_000_000
    return m >= 10 || Math.abs(m - Math.round(m)) < 0.05 ? `${Math.round(m)}M` : `${m.toFixed(1)}M`
  }
  if (n >= 1000) {
    const k = n / 1000
    return k >= 100 || Math.abs(k - Math.round(k)) < 0.05 ? `${Math.round(k)}K` : `${k.toFixed(1)}K`
  }
  return String(Math.round(n))
}

function fmtPct(part: number, total: number): string {
  if (!total || total <= 0 || part <= 0) return '0%'
  const p = (part / total) * 100
  return p >= 10 ? `${p.toFixed(1)}%` : `${p.toFixed(1)}%`
}

/** Vis kun læsbart filnavn (basename) med pæn midter-forkortelse hvis meget langt. */
function readableFileName(fullPath: string): string {
  const base = fullPath.split('/').pop() || fullPath
  if (base.length <= 34) return base
  return `${base.slice(0, 23)}…${base.slice(-9)}`
}

function relativeTimeAgo(iso?: string): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (!Number.isFinite(t)) return ''
  const diffMin = Math.max(0, Math.round((Date.now() - t) / 60_000))
  if (diffMin < 1) return 'just now'
  if (diffMin < 60) return `${diffMin}m ago`
  const h = Math.round(diffMin / 60)
  if (h < 24) return `${h} ${h === 1 ? 'hour' : 'hours'} ago`
  const d = Math.round(h / 24)
  return `${d} ${d === 1 ? 'day' : 'days'} ago`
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
  config, kind, root, refreshKey = 0,
  working,
  sessionId,
  onVaelgWorkspace, onVaelgMappe,
  komprimerVed = 0, kontekstTokens = 0, overheadTokens = 0, modelWindow = 0,
  compacting = false, lastCompactAt = '', onManualCompact,
  gitMissing = false, installingTool = '', onInstallTool,
  evidence, onOpenSource, onOpenBackground, onOpenAgent, onOpenSideopgaver, sideHandlinger,
  fuld = false, onFuld, onClose,
}: {
  config?: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  refreshKey?: number
  working: boolean
  totalTokens?: number
  evidence?: EnvironmentEvidence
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
  const [kontekstDetalje, setKontekstDetalje] = useState<KontekstResume | null>(null)

  const { opgaver: sideTasks } = useSideTasks(config)
  const aabneSideTasks = useMemo(
    () => (sideTasks ?? []).filter((t) => t.status !== 'completed' && t.status !== 'dismissed'),
    [sideTasks],
  )

  // Sektionernes foldetilstand (matcher billede-01 som standard:
  // Context sammenfoldet, Connectors sammenfoldet, Outputs udfoldet).
  const [contextOpen, setContextOpen] = useState(false)
  /** Subagenter er sammenfoldet som standard — de fylder kun naar nogen
   *  faktisk arbejder, og den foldede linje viser antallet. */
  const [subAgenterOpen, setSubAgenterOpen] = useState(false)
  /** Tasks er UDFOLDET som standard: en foldet sektion skjuler netop det
   *  vi flyttede dem ud af chatten for at gøre synligt (4/12-2026). */
  const [tasksOpen, setTasksOpen] = useState(true)
  /** Hvilken baggrundsrække der har et stop i gang — knappen lukkes mens
   *  kaldet kører, så et dobbeltklik ikke sender to stop. */
  const [busyId, setBusyId] = useState('')
  const [outputsOpen, setOutputsOpen] = useState(true)
  /** Changes (aendrede filer) og Kilder er egne sektioner (Bjoern 30/12-2026). */
  const [changesOpen, setChangesOpen] = useState(true)
  const [kilderOpen, setKilderOpen] = useState(true)
  /** Background tasks foldet sammen som standard? Samme form som de fire
   * andre sektioner (Bjørn 5/12-2026): pilen skal vaere synlig i BEGGE
   * tilstande, ellers ser sektionen ikke ud som om den kan foldes. */
  const [bgOpen, setBgOpen] = useState(true)
  /** Rutiner har sin EGEN fold-sektion (Bjørn 6/12-2026): «rutiner bør have sin
   *  egen fold sektion». De lå før blandet ind i Background tasks sammen med
   *  wakeups og jobs, så en rutine og et job stod som samme slags række. */
  const [rutinerOpen, setRutinerOpen] = useState(false)
  const [ctxSubOpen, setCtxSubOpen] = useState<Record<string, boolean>>({})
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

  // Hent detaljeret kontekst-fordeling når Context foldes ud.
  useEffect(() => {
    if (!config || !contextOpen) return
    let cancelled = false
    Promise.resolve()
      .then(() => getKontekst(config, sessionId ?? undefined))
      .then((d) => { if (!cancelled) setKontekstDetalje(d) })
      .catch(() => { if (!cancelled) setKontekstDetalje(null) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId, contextOpen, refreshKey])

  // Samme autoritative baggrundsdata som JobsPanel (jobs + agenter + rutiner + wakeups).
  const hentBaggrund = useCallback(() => {
    if (!config) return
    let cancelled = false
    void Promise.allSettled([
      Promise.resolve().then(() => listJobs(config, true, sessionId)),
      Promise.resolve().then(() => getKontraktOverblik(config, 'panel')),
      Promise.resolve().then(() => listRoutines(config)),
      Promise.resolve().then(() => apiFetch<SchedulingState>(config, '/api/scheduling/state')),
    ]).then(([jobsRes, kontraktRes, rutineRes, schedRes]) => {
      if (cancelled) return
      if (jobsRes.status === 'fulfilled') {
        setLiveJobs((old) => fromSnapshot(jobsRes.value, old.cursor, old))
      }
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
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  useEffect(() => {
    const cancel = hentBaggrund()
    const id = window.setInterval(() => { if (!document.hidden) hentBaggrund() }, 8000)
    return () => { cancel?.(); window.clearInterval(id) }
  }, [hentBaggrund])

  // Live jobstrøm. Pollingen ovenfor er nu kun et fald-tilbage-lag: når strømmen
  // er forbundet, kommer hvert job-event med det samme i stedet for op til 8 s
  // senere — og panelet viser præcis det samme som JobsPanel, fordi det ER den
  // samme strøm og den samme reduktion.
  useEffect(() => {
    if (!config) return
    const stream = startJobsStream(config, {
      sessionId,
      onEvent: (event) => setLiveJobs((old) => applyJobEvent(old, event)),
      onError: () => { /* snapshot-pollingen dækker hullet */ },
    })
    return () => stream.abort()
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  // Kilder fra samtalens evidens (bevares så kilde-inspectoren virker 100%).
  const kilder = useMemo(() => {
    const set = new Set<string>()
    const ud: SourceEvidence[] = []
    for (const kilde of evidence?.sources ?? []) {
      if (set.has(kilde.domaene)) continue
      set.add(kilde.domaene)
      ud.push(kilde)
    }
    return ud.slice(-SYNLIGE_KILDER)
  }, [evidence])

  // Beregn kontekst-tal fra faktiske data.
  const denom = komprimerVed > 0 ? komprimerVed : (modelWindow > 0 ? modelWindow : 0)
  const totalUsed = Math.max(0, kontekstTokens) + Math.max(0, overheadTokens)
  const pct = kontekstProcent(kontekstTokens, denom)
  const pctClass = pct === null ? '' : pct >= 85 ? ' is-high' : pct >= 70 ? ' is-mid' : ''
  const freeTokens = denom > 0 ? Math.max(0, denom - totalUsed) : 0
  const untilCompact = komprimerVed > 0 ? Math.max(0, komprimerVed - kontekstTokens) : 0
  const msgPct = denom > 0 ? Math.min(100, (Math.max(0, kontekstTokens) / denom) * 100) : 0
  const overheadPct = denom > 0 ? Math.min(100 - msgPct, (Math.max(0, overheadTokens) / denom) * 100) : 0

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

  // Aktive elementer vist kompakt i Miljø (rutiner, wakeups, kørende jobs/agenter).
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
        id: `job:${j.id}`,
        title: j.navn,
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
    return items.slice(0, 4)
  }, [rutiner, wakeups, koerendeJobs, aktiveAgenter, config])

  const repoDisplay = git?.repo && git.repo !== 'repo' ? git.repo : 'jarvis-v2'
  const pathDisplay = kind === 'workstation' ? root : (root === 'repo' ? '/media/projects' : root)
  // Top-dir udledes af STIEN, ikke af git-svaret — ellers skifter navnet når git
  // ikke svarer. Kender vi mappen kun som «repo», bruges git-repoets navn.
  const topDir = root && root !== 'repo' ? (mappeNavn(root) || repoDisplay) : repoDisplay
  const visteFiler = filer.slice(0, SYNLIGE_OUTPUTS)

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


      <div className="miljoe-skel" />

      {/* ── 3. Subagenter — kørende agenter med samme række-form som Tasks ──
          Bjoern 4/12-2026: «connector i environment panelet skal beholde form og
          funktion men laves om til subagenter og når den folde ud viser den så
          kørende agenter osse med state ikon lige som tasks sectionen under».
          Formen er derfor Tasks-rækkens egne klasser: samme status-ikon, samme
          titel-felt, samme højre-meta. Kun indholdet er et andet. */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={subAgenterOpen}
          onClick={() => setSubAgenterOpen((o) => !o)}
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

      <div className="miljoe-skel" />

      {/* ── 4. Tasks (sideopgaver) — flyttet herind fra chatview 4/12-2026 ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={tasksOpen}
          onClick={() => setTasksOpen((o) => !o)}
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
            {aabneSideTasks.length === 0 ? (
              <div className="miljoe-muted miljoe-tom">Ingen aabne sideopgaver</div>
            ) : (
              <ul className="miljoe-task-list">
                {aabneSideTasks.slice(0, 5).map((t) => (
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
                ))}
              </ul>
            )}
            {aabneSideTasks.length > 5 && onOpenSideopgaver && (
              <button type="button" className="miljoe-show-more" onClick={onOpenSideopgaver}>
                Vis alle {aabneSideTasks.length}
              </button>
            )}
          </div>
        )}
      </section>

      <div className="miljoe-skel" />

      {/* ── Changes — ændrede filer i arbejdstræet ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={changesOpen}
          onClick={() => setChangesOpen((o) => !o)}
        >
          <span className="miljoe-navn">Changes</span>
          {changesOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!changesOpen && filer.length > 0 && (
            <span className="miljoe-vaerdi">{filer.length}</span>
          )}
        </button>

        {changesOpen && (
          filer.length > 0 ? (
            <ul className="miljoe-filer">
              {filer.slice(0, SYNLIGE_OUTPUTS).map((f) => (
                <li key={f.path}>
                  <button
                    type="button"
                    className="miljoe-fil-btn"
                    title={f.path}
                    onClick={() => visAendring(f.path)}
                  >
                    <FileText size={14} className="miljoe-row-icon" aria-hidden="true" />
                    <span className="miljoe-filnavn">{readableFileName(f.path)}</span>
                    <span className="miljoe-fil-delta">+{f.added} −{f.removed}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="miljoe-muted miljoe-tom">Ingen ændringer</div>
          )
        )}
      </section>

      <div className="miljoe-skel" />

      {/* ── Kilder — kilderne bag samtalens evidens ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={kilderOpen}
          onClick={() => setKilderOpen((o) => !o)}
        >
          <span className="miljoe-navn">Kilder</span>
          {kilderOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!kilderOpen && (
            <span className="miljoe-vaerdi">{kilder.length === 0 ? '—' : kilder.length}</span>
          )}
        </button>

        {kilderOpen && (
          kilder.length === 0 ? (
            <div className="miljoe-muted miljoe-tom">Ingen kilder endnu</div>
          ) : (
            <ul className="miljoe-filer">
              {kilder.map((kilde) => (
                <li key={kilde.url}>
                  <button
                    type="button"
                    className="miljoe-fil-btn"
                    title={kilde.url}
                    onClick={() => onOpenSource?.(kilde)}
                  >
                    <span className="miljoe-filnavn">{kilde.domaene}</span>
                  </button>
                </li>
              ))}
            </ul>
          )
        )}
      </section>

      <div className="miljoe-skel" />

      {/* ── 4. Outputs ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={outputsOpen}
          onClick={() => setOutputsOpen((o) => !o)}
        >
          <span className="miljoe-navn">Outputs</span>
          {outputsOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!outputsOpen && filer.length > 0 && (
            <span className="miljoe-vaerdi">{filer.length}</span>
          )}
        </button>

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
            <div className="miljoe-muted miljoe-tom">Ingen filer endnu</div>
          )
        )}

      </section>

      <div className="miljoe-skel" />

      {/* ── 2. Context ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={contextOpen}
          onClick={() => setContextOpen((o) => !o)}
        >
          <span className="miljoe-navn">Context</span>
          {contextOpen
            ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
            : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
          {!contextOpen && (
            <span className="miljoe-ctx-compact">
              <span className="miljoe-vaerdi">{pct === null ? '—' : `${pct}%`}</span>
              <span className="miljoe-ctx-pill" role="presentation">
                <span
                  className={`miljoe-ctx-pill-fill${pctClass}`}
                  style={{ width: `${pct ?? 0}%` }}
                />
              </span>
            </span>
          )}
        </button>

        {contextOpen && (
          <div className="miljoe-ctx-body">
            <div className="miljoe-ctx-summary">
              <span className="miljoe-ctx-used">{pct === null ? '—' : `${pct}% used`}</span>
              <span className="miljoe-ctx-ratio">
                {denom > 0 ? `${fmtTokens(totalUsed)} / ${fmtTokens(denom)}` : fmtTokens(totalUsed)}
              </span>
            </div>

            <div className="miljoe-ctx-segbar" role="presentation">
              {msgPct > 0 && (
                <span className="miljoe-seg is-msg" style={{ width: `${msgPct}%` }} />
              )}
              {overheadPct > 0 && (
                <span className="miljoe-seg is-sys" style={{ width: `${overheadPct}%` }} />
              )}
            </div>

            <div className="miljoe-ctx-autoline">
              <span className="miljoe-ctx-autolabel">Auto-compact at</span>
              <span className="miljoe-ctx-autoval">{komprimerVed > 0 ? `Auto (${fmtTokens(komprimerVed)})` : 'Auto'}</span>
            </div>
            <p className="miljoe-ctx-desc">
              Lower uses less of your limit. Jarvis summarizes older messages at the threshold.
            </p>

            <ul className="miljoe-ctx-list">
              <li className="miljoe-ctx-row">
                <span className="miljoe-swatch is-msg" aria-hidden="true" />
                <span className="miljoe-ctx-cat">Messages</span>
                <span className="miljoe-ctx-tok">{fmtTokens(kontekstTokens)}</span>
                <span className="miljoe-ctx-pct">{fmtPct(kontekstTokens, denom)}</span>
              </li>
              {overheadTokens > 0 && (
                <li className="miljoe-ctx-row">
                  <span className="miljoe-swatch is-sys" aria-hidden="true" />
                  <span className="miljoe-ctx-cat">System &amp; tools</span>
                  <span className="miljoe-ctx-tok">{fmtTokens(overheadTokens)}</span>
                  <span className="miljoe-ctx-pct">{fmtPct(overheadTokens, denom)}</span>
                </li>
              )}
              {kontekstDetalje?.har_data && kontekstDetalje.tegn > 0 && (
                <li className="miljoe-ctx-row">
                  <span className="miljoe-swatch is-mcp" aria-hidden="true" />
                  <span className="miljoe-ctx-cat">Last turn prompt</span>
                  <span className="miljoe-ctx-tok">~{fmtTokens(Math.round(kontekstDetalje.tegn / 4))}</span>
                  <span className="miljoe-ctx-pct">{fmtPct(Math.round(kontekstDetalje.tegn / 4), denom)}</span>
                </li>
              )}
            </ul>

            {denom > 0 && (
              <ul className="miljoe-ctx-list miljoe-ctx-list-gap">
                <li className="miljoe-ctx-row">
                  <span className="miljoe-swatch is-free" aria-hidden="true" />
                  <span className="miljoe-ctx-cat">Free space</span>
                  <span className="miljoe-ctx-tok">{fmtTokens(freeTokens)}</span>
                  <span className="miljoe-ctx-pct">{fmtPct(freeTokens, denom)}</span>
                </li>
              </ul>
            )}

            {kontekstDetalje?.har_data && (
              <div className="miljoe-ctx-subs">
                {kontekstDetalje.filer.length > 0 && (
                  <div className="miljoe-ctx-sub">
                    <button
                      type="button"
                      className="miljoe-ctx-subbtn"
                      aria-expanded={Boolean(ctxSubOpen.files)}
                      onClick={() => setCtxSubOpen((s) => ({ ...s, files: !s.files }))}
                    >
                      {ctxSubOpen.files ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                      <span>Files</span>
                      <span className="miljoe-ctx-subcnt">{kontekstDetalje.filer.length}</span>
                    </button>
                    {ctxSubOpen.files && (
                      <div className="miljoe-ctx-chips">
                        {kontekstDetalje.filer.slice(0, 12).map((f) => (
                          <span key={f} className="miljoe-ctx-chip" title={f}>{readableFileName(f)}</span>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                {kontekstDetalje.kilder.length > 0 && (
                  <div className="miljoe-ctx-sub">
                    <button
                      type="button"
                      className="miljoe-ctx-subbtn"
                      aria-expanded={Boolean(ctxSubOpen.sources)}
                      onClick={() => setCtxSubOpen((s) => ({ ...s, sources: !s.sources }))}
                    >
                      {ctxSubOpen.sources ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                      <span>Context sources</span>
                      <span className="miljoe-ctx-subcnt">{kontekstDetalje.kilder.length}</span>
                    </button>
                    {ctxSubOpen.sources && (
                      <div className="miljoe-ctx-chips">
                        {kontekstDetalje.kilder.slice(0, 14).map((k) => (
                          <span key={k} className="miljoe-ctx-chip" title={k}>{k}</span>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="miljoe-ctx-footer">
              <span className="miljoe-ctx-until">
                {komprimerVed > 0 ? `${fmtTokens(untilCompact)} until auto-compact` : 'Auto-compact ready'}
              </span>
              {onManualCompact && (
                <button
                  type="button"
                  className="miljoe-compact-btn"
                  disabled={compacting || !sessionId}
                  onClick={onManualCompact}
                >
                  {compacting ? 'Compacting…' : 'Compact session'}
                </button>
              )}
            </div>

            {lastCompactAt && (
              <div className="miljoe-ctx-compacted">Compacted {relativeTimeAgo(lastCompactAt)}</div>
            )}
          </div>
        )}
      </section>

      <div className="miljoe-skel" />

      {/* ── 5. Rutiner — egen fold-sektion (Bjørn 6/12-2026) ── */}
      <section className="miljoe-sec">
        <button
          type="button"
          className="miljoe-sec-toggle"
          aria-expanded={rutinerOpen}
          onClick={() => setRutinerOpen((o) => !o)}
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
                          void routineAction(config, r.routine_id, 'pause').finally(() => hentBaggrund())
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

      <div className="miljoe-skel" />

      {/* ── 6. Background tasks ── */}
      <section className="miljoe-sec">
        <div className="miljoe-sec-head">
          <button
            type="button"
            className="miljoe-sec-toggle"
            aria-expanded={bgOpen}
            onClick={() => setBgOpen((o) => !o)}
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
          {activeBgItems.map((item) => {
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
                        void item.onStop!().finally(() => { setBusyId(''); hentBaggrund() })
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
