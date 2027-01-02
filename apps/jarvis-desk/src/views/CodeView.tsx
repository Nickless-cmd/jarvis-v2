import { ContextualFollowups } from '../components/rich/ContextualFollowups'
import { maaPolle, AKTIVE_RUNS_LOFT_SYNLIG_MS } from '../lib/ro'
import { useRammeReducer } from '../lib/useRammeReducer'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useVoiceConversation } from '../hooks/useVoiceConversation'
import { VoiceConversation } from '../components/chat/VoiceConversation'
import { PanelRight, Lock, ShieldCheck, FolderOpen, SquareStack, Diff, Bot, Globe, ListTodo, Monitor, Search, LayoutList, Terminal, Folder, Share2 } from 'lucide-react'
import { onPauseLuk, onPauseSvar } from '../lib/pauseAsk'
import { useStreamForSession } from '../hooks/useStreamForSession'
import { usePermission } from '../hooks/usePermission'
import { useSettings } from '../hooks/useSettings'
import { useSessions } from '../hooks/useSessions'
import { usePanel } from '../hooks/usePanel'
import { usePersistedState } from '../hooks/usePersistedState'
import { readModelPrefs, readThinkingMode } from '../lib/composerPrefs'
import { CodeMessageRows, liveCodeRow } from '../components/code/CodeMessageRows'
import { udenAktivRun, normaliseretTekst } from '../lib/transcriptFilter'
import { levendeReaktionForUkendtBesked } from '../lib/liveReaktion'
import { WidgetPrompt } from '../components/rich/WidgetBlock'
import { Composer, type ComposerSendOpts } from '../components/shell/Composer'
import { GenoptagelsesVarsel } from '../components/feedback/GenoptagelsesVarsel'
import { InterruptedBanner } from '../components/feedback/InterruptedBanner'
import { HangPrompt } from '../components/feedback/HangPrompt'
import { ErrorBanner } from '../components/feedback/ErrorBanner'
import { fletGodkendelser, synligeRaekker } from '../lib/godkendelseIFolden'
import { GodkendelsesKort } from '../components/feedback/GodkendelsesKort'
import { PauseAskKort } from '../components/feedback/PauseAskKort'
import { PresenceDot } from '../components/shell/PresenceDot'
import { DESK_CHROME } from '../lib/deskChrome'
import { ConnectionPill } from '../components/shell/ConnectionPill'
import { GitChip } from '../components/shell/GitChip'
import { EnvironmentPanel } from '../components/code/EnvironmentPanel'
import { DeskDock, type DockToolPanel } from '../components/panel/DeskDock'
import { TerminalPanel } from '../components/panel/TerminalPanel'
import { FilesPanel } from '../components/panel/FilesPanel'
import { CentralBadge } from '../components/shell/CentralBadge'
import { PeakBadge } from '../components/shell/PeakBadge'
import { AndenEnhedMaerke } from '../components/shell/AndenEnhedMaerke'
import { JobsPanel } from '../components/shell/JobsPanel'
import { SideOpgaveListe } from '../components/shell/SideOpgaveListe'
import { SideOpgaveDialog } from '../components/SideOpgaveDialog'
import { ShareDialog } from '../components/shell/ShareDialog'
import { ChangesPanel } from '../components/shell/ChangesPanel'
import { JarvisBrowserPanel } from '../components/browser/JarvisBrowserPanel'
import { DesktopPanel } from '../components/desktop/DesktopPanel'
import { hasHostCapability } from '../lib/host'
import { ArtifactsPanel } from '../components/panel/ArtifactsPanel'
import { PlansPanel } from '../components/panel/PlansPanel'
import { PrPanel } from '../components/panel/PrPanel'
import { AgentPanel } from '../components/AgentPanel'
import { UsagesPanel } from '../components/UsagesPanel'
import { paaAendringsFokus, visAendring } from '../lib/aendringsFokus'
import { registrerSkaerm } from '../lib/skaermRegister'
import { listJobs } from '../lib/jobsApi'
import { SystemHealth } from '../components/shell/SystemHealth'
import { MessageRail } from '../components/chat/MessageRail'
import { VisAeldre } from '../components/code/VisAeldre'
import { useVindueretHistorik } from '../lib/vindueretHistorik'
import { useRailAnkre } from '../lib/useRailAnkre'
import { skalGenhente } from '../lib/komprimeringsVagt'
import { useFastgjorte } from '../hooks/useFastgjorte'
import { useBeskedStemmer } from '../hooks/useBeskedStemmer'
import { useFladeStemmer } from '../hooks/useFladeStemmer'
import { FladeStemmerContext } from '../components/rich/NativeRichBlock'
import { useBeskedReaktioner } from '../hooks/useBeskedReaktioner'
import { useChatFlow } from '../hooks/useChatFlow'
import { GreetingHero } from '../components/chat/GreetingHero'
import { erKodeSamtale } from '../lib/sessionGroups'
import { erDesk } from '../lib/vaert'
import { onHighlight } from '../lib/fileTreeHighlight'
import { useRefPanelLytting } from '../lib/refAabn'
import { getWorkspaceTrust, setWorkspaceTrust, getContextInfo, getContextUsage, compactNow, getActiveRunSessions, followRun, warmSession, steerRun, cancelRun, cancelActiveRun, type CompactionStats } from '../lib/api'
import { streamReducer, initialStreamState, liveBlokke } from '../lib/streamReducer'
import { useOnline } from '../hooks/useOnline'
import { useSendeKoe } from '../hooks/useSendeKoe'
import { KoeChip } from '../components/transcript/KoeChip'
import { TilbagespolBanner } from '../components/transcript/TilbagespolBanner'
import { useTilbagespol } from '../hooks/useTilbagespol'
import { JumpToLatest } from '../components/transcript/JumpToLatest'
import { useChatScroll } from '../lib/useChatScroll'
import { useNyeBeskeder } from '../hooks/useNyeBeskeder'
import { HeaderMere } from '../components/shell/HeaderMere'
import { useFigurVist } from '../lib/figurVist'
import '../styles/transcript-ydelse.css'
import { useRaekkeFn, useSenesteFn } from '../lib/stabileHandlinger'
import type { SideOpgaveHandlinger } from '../components/chat/SideOpgaveKort'
import { startSideOpgave, worktreeTilOpgave } from '../lib/sideOpgaveStart'
import { StickyPrompt } from '../components/transcript/StickyPrompt'
import { buildEnvironmentEvidence, mergeEnvironmentEvidence } from '../lib/environmentEvidence'
import { varighedFraTider } from '../lib/turTid'
import { svarPacingGate } from '../lib/svarPacing'

// Navngivne server-roots (matcher backend _allowed_roots). Owner: hele kodebasen
// (repo) + runtime-home (~/.jarvis-v2/) + eget workspace. Member: KUN eget workspace.
const OWNER_ROOTS = ['repo', 'jarvis-v2', 'workspace'] as const
const MEMBER_ROOTS = ['workspace'] as const

// Pæne labels til root-vælgeren.
const ROOT_LABELS: Record<string, string> = {
  repo: 'Kodebase', 'jarvis-v2': 'Runtime (~/.jarvis-v2)', workspace: 'Mit workspace',
}

type WsKind = 'container' | 'workstation'
type Role = 'owner' | 'partner' | 'member' | 'guest'

/** Native mappe-vælger (Electron). Returnerer valgt sti eller null udenfor app'en. */
async function pickFolder(): Promise<string | null> {
  const bridge = (window as unknown as { jarvisDesk?: { pickFolder?: () => Promise<string | null> } }).jarvisDesk
  if (!bridge?.pickFolder) return null
  return bridge.pickFolder()
}

/** Genstarter af follow-strømmen UDEN fremgang før vi giver op (16/11-2026).
 *  Samme loft som ChatView: `followRun` har sit eget loft på 7 forsøg pr.
 *  forbindelse, men hver ny `followRun` starter det forfra — så uden dette loft
 *  kunne et run der aldrig blev terminalt holde klienten i en uendelig løkke.
 *  Code mode havde slet ikke mekanismen: et enkelt netværksbrud midt i et run
 *  efterlod den passive klient død resten af runnet. */
const MAX_FOLLOW_GENSTART = 5

/** Code mode: Jarvis koder i et valgt workspace — server (repo/dit workspace) eller
 *  en mappe på din egen computer (via operator-bridgen). Stream i midten; foldbare
 *  fil-træ- og preview-paneler i højre. Layout spejler chat (centreret velkomst). */
export function CodeView({
  sessionId, userName, role = 'owner', onOpenPrivacy,
}: { sessionId: string | null; userName?: string; role?: Role; onOpenPrivacy?: () => void }) {
  const stream = useStreamForSession(sessionId)
  const { permission } = usePermission()
  const { settings, auth } = useSettings()
  const sessions = useSessions()
  const panel = usePanel()
  const isOwner = role === 'owner'
  const serverRoots = isOwner ? OWNER_ROOTS : MEMBER_ROOTS
  // Toggle-label: server-side vs egen computer. Det konkrete root (Kodebase/
  // Runtime/Mit workspace) vises i selve root-vælgeren ved siden af.
  const serverLabel = 'Server'

  // Husk sidste workspace-valg på tværs af genstart (kind/root/sti). Trust ligger
  // server-side; uden dette mistede man bare SELEKTIONEN og skulle re-vælge mappe.
  const savedWs = (() => {
    try { return JSON.parse(localStorage.getItem('jarvis-desk:code-ws') || '{}') } catch { return {} }
  })() as { kind?: WsKind; root?: string; wsPath?: string }
  const canUseLocalWorkspace = hasHostCapability('folder-picker')
  const [kind, setKind] = useState<WsKind>(canUseLocalWorkspace && savedWs.kind === 'workstation' ? 'workstation' : 'container')
  const [root, setRoot] = useState<string>(savedWs.root && serverRoots.includes(savedWs.root as never) ? savedWs.root : serverRoots[0])
  const [wsPath, setWsPath] = useState<string>(savedWs.wsPath || '') // valgt workstation-mappe
  // Panel-tilstand huskes i localStorage (Bjørn 4/10-2026: «appen husker ikk om
  // de var åbne … alle paneler nulstiller ved app genstart»).
  const [filesOpen, setFilesOpen] = usePersistedState('jarvis-desk:panel:files', false) // selvstændigt fil-panel
  const [terminalOpen, setTerminalOpen] = usePersistedState('jarvis-desk:panel:terminal', false) // selvstændigt terminal-panel
  const [highlightPath, setHighlightPath] = useState<string>('') // Jarvis-styret highlight
  const [trusted, setTrusted] = useState<boolean | null>(null)
  const [compactAt, setCompactAt] = useState(0)
  const [contextTokens, setContextTokens] = useState(0)
  const [overheadTokens, setOverheadTokens] = useState(0)
  const [modelWindow, setModelWindow] = useState(0)
  const [lastCompactAt, setLastCompactAt] = useState('')
  const [compacting, setCompacting] = useState(false)
  const [compactions, setCompactions] = useState<CompactionStats[]>([])
  const komprRef = useRef<{ sid: string | null; v: string | null }>({ sid: null, v: null })
  // Ringens tal, meldt op fra Composer. Miljoe-feltet skal vise DET SAMME —
  // ellers staar der to «Kontekst»-procenter der er uenige (Bjoern 8/9-2026).
  const [gauge, setGauge] = useState<{ tokens: number; denominator: number; provider: string; model: string }>({
    tokens: 0, denominator: 0, provider: '', model: '',
  })
  const [gitRefresh, setGitRefresh] = useState(0) // bumpes når et run slutter → GitChip gen-henter
  // Miljø-felt: toggle som panel-ikonerne. null = auto (vis ved fuld skærm / bredt
  // vindue, skjul når smalt så det ikke dækker chatten). Bruger kan overstyre.
  const [envManual, setEnvManual] = usePersistedState<boolean | null>('jarvis-desk:panel:env', null)
  const [winW, setWinW] = useState<number>(typeof window !== 'undefined' ? window.innerWidth : 1920)
  useEffect(() => {
    const onResize = () => setWinW(window.innerWidth)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  const envWide = winW >= 1180 // proxy for "fuld skærm / bredt nok til ikke at overlappe"
  const envOpen = (envManual ?? envWide)

  // Dependency-gate: er git til stede på maskinen? (Electron deps-bro; web → antag ja.)
  const [gitMissing, setGitMissing] = useState(false)
  const [installingTool, setInstallingTool] = useState('')
  const depsBridge = () =>
    (window as unknown as { jarvisDesk?: { deps?: {
      detect: () => Promise<{ tool: string; present: boolean }[]>
      install: (t: string) => Promise<{ ok: boolean }>
    } } }).jarvisDesk?.deps
  useEffect(() => {
    const d = depsBridge()
    if (!d) return
    let cancelled = false
    void d.detect().then((tools) => {
      const git = tools.find((t) => t.tool === 'git')
      if (!cancelled && git) setGitMissing(!git.present)
    }).catch(() => { /* ignore */ })
    return () => { cancelled = true }
  }, [])
  const onInstallTool = (tool: string) => {
    const d = depsBridge()
    if (!d || installingTool) return
    setInstallingTool(tool)
    void d.install(tool).then((r) => { if (r.ok && tool === 'git') setGitMissing(false) })
      .finally(() => setInstallingTool(''))
  }

  // Session-akkumulering til miljø-feltet: token- og tool-totaler over hele
  // sessionen. Detaljerne genbygges fra transcriptets strukturerede evidence.
  // Cross-device live-state (effekter wires længere nede): bruges allerede her i
  // miljø-felt-beregningen, så deklarationen skal stå før den.
  const [bgActive, setBgActive] = useState(false)
  // run-id'et på det baggrunds-run active-runs fandt (null hvis serveren ikke oplyser det)
  const [bgRunId, setBgRunId] = useState<string | null>(null)
  const [followState, followDispatch] = useRammeReducer(streamReducer, initialStreamState)
  const followCtrlRef = useRef<{ abort: () => void } | null>(null)
  // Genstarter af follow-strømmen (16/11-2026, portet fra ChatView): tælleren
  // hæves kun ved et ægte netværksbrud og nulstilles af ÆGTE fremgang, så et
  // langt, sundt run stadig må genoptage mange gange.
  const [followRetry, setFollowRetry] = useState(0)
  const followForsoegRef = useRef(0)
  const followSidsteRunRef = useRef<string | null>(null)

  // Hjælper: indlæs gemte session-stats fra localStorage.
  function _loadStats(sid: string | null): { tokens: number; toolCalls: number } {
    if (!sid) return { tokens: 0, toolCalls: 0 }
    try {
      const raw = localStorage.getItem(`jarvis-desk:session-stats:${sid}`)
      const parsed = raw ? JSON.parse(raw) as { tokens?: unknown; toolCalls?: unknown } : {}
      return {
        tokens: typeof parsed.tokens === 'number' ? parsed.tokens : 0,
        toolCalls: typeof parsed.toolCalls === 'number' ? parsed.toolCalls : 0,
      }
    } catch { return { tokens: 0, toolCalls: 0 } }
  }
  // Hjælper: gem session-stats til localStorage.
  function _saveStats(sid: string, tokens: number, toolCalls: number) {
    try { localStorage.setItem(`jarvis-desk:session-stats:${sid}`, JSON.stringify({ tokens, toolCalls })) }
    catch { /* localStorage utilgængelig — ignorér */ }
  }

  // Foldes når et run slutter (working → ikke-working); nulstilles ved session-skift.
  // PERSISTENT: totalerne gemmes i localStorage pr. sessionId. Ældre poster kan
  // have en `tools`-liste; den ignoreres, fordi transcriptet er autoriteten.
  const initStats = useRef(_loadStats(sessionId))
  const [sessTokens, setSessTokens] = useState(initStats.current.tokens)
  const [sessToolCalls, setSessToolCalls] = useState(initStats.current.toolCalls)
  const prevStatusRef = useRef(stream.status)
  // Per-run dedup-vagt for reconcile (D1, 29. jun): uden den kan en re-render mens
  // status stadig er 'done' (eller onComplete's message_stop-gendispatch) reconcile
  // SAMME assistant-svar to gange → dublet i transcript. ChatView har haft denne
  // vagt; code-mode manglede den.
  const reconciledForRun = useRef<string | null>(null)
  // Prewarm-on-return (jarvis-code): varm sessionens DeepSeek-prefix når code-view
  // vises / vinduet får fokus igen, så første besked efter en pause rammer cachen
  // i stedet for cold prefill (~32k). Server throttler 45s; best-effort. Samme fix
  // som desk-chat. Se warmSession / session_prewarm.
  useEffect(() => {
    if (!settings || !sessionId) return
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    warmSession(cfg, sessionId)
    const onFocus = () => { warmSession(cfg, sessionId) }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [settings, sessionId])

  // Anonym ref til at gemme FORRIGE sessionsId (så vi kan gemme dens stats ved skift).
  const prevSessionRef = useRef<string | null>(sessionId)
  useEffect(() => {
    const prev = prevSessionRef.current
    prevSessionRef.current = sessionId
    if (prev && prev !== sessionId) {
      // Gem forrige sessions stats inden vi rydder.
      _saveStats(prev, sessTokens, sessToolCalls)
    }
    const loaded = _loadStats(sessionId)
    setSessTokens(loaded.tokens)
    setSessToolCalls(loaded.toolCalls)
    prevStatusRef.current = stream.status
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId])
  // Persistér session-totaler ved enhver ændring.
  const persistTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => {
    if (!sessionId) return
    // Debounced: skriv til localStorage max 1 gang pr. 500ms for at undgå
    // skrive-storm under en tool-tung tur.
    if (persistTimer.current) clearTimeout(persistTimer.current)
    persistTimer.current = setTimeout(() => _saveStats(sessionId, sessTokens, sessToolCalls), 500)
    return () => { if (persistTimer.current) clearTimeout(persistTimer.current) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessTokens, sessToolCalls])
  useEffect(() => {
    const prev = prevStatusRef.current
    prevStatusRef.current = stream.status
    if (prev === 'working' && stream.status !== 'working') {
      const tb = stream.blocks
        .filter((b) => b.type === 'tool_use')
        .map((b) => ({ name: (b as { name?: string }).name || '', input: ((b as { input?: Record<string, unknown> }).input) || {} }))
      setSessTokens((t) => t + (stream.usage.output || 0))
      setSessToolCalls((c) => c + tb.length)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream.status])
  // CROSS-DEVICE tool-akkumulator (mobil-run): message_start NULSTILLER
  // followState.blocks pr. agentisk tur, så en snapshot ved run-slut ser kun
  // SIDSTE turs blocks → tool-ture tabes. Vi tæller derfor tool_use på
  // EVENT-niveau (i follow-callbacken nedenfor), uafhængigt af React-batching og
  // blocks-reset. bgTools vises live i miljø-feltet og foldes ind i session-
  // totalerne når runnet er HELT slut (bgActive true→false).
  const [bgTools, setBgTools] = useState<{ name: string; input: Record<string, unknown> }[]>([])
  // Fold cross-device tokens ind pr. tur (followState.usage.output nulstilles ved
  // ny tur, så kumulativt = sessTokens + nuværende turs output). Tools håndteres
  // af bgTools-akkumulatoren, IKKE her.
  const prevFollowRef = useRef(followState.status)
  useEffect(() => {
    const prev = prevFollowRef.current
    prevFollowRef.current = followState.status
    if (prev === 'working' && followState.status !== 'working') {
      setSessTokens((t) => t + (followState.usage.output || 0))
      setGitRefresh((n) => n + 1) // git/diff kan have ændret sig via mobil-runnet
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [followState.status])
  // Når et cross-device run er HELT slut (latch udløbet): fold tælleren ind.
  // Selve evidence kommer fra transcriptets strukturerede blokke.
  const prevBgActiveRef = useRef(bgActive)
  useEffect(() => {
    const was = prevBgActiveRef.current
    prevBgActiveRef.current = bgActive
    if (was && !bgActive && bgTools.length) {
      setSessToolCalls((c) => c + bgTools.length)
      setBgTools([])
    } else if (!was && bgActive) {
      setBgTools([]) // nyt run → frisk akkumulator
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bgActive])
  // Live (igangværende run) lægges oven i session-totalerne så tallene er "live".
  // Både vores eget lokale run OG et fulgt cross-device run (mobil).
  const bgWorking = bgActive && stream.status !== 'working'
  const historicalEvidence = useMemo(() => buildEnvironmentEvidence(
    sessions.messages.filter((message) => message.role === 'assistant').map((message) => message.content),
  ), [sessions.messages])
  const localEvidence = useMemo(
    () => buildEnvironmentEvidence(stream.status === 'working' ? [stream.blocks] : []),
    [stream.blocks, stream.status],
  )
  const followedEvidence = useMemo(
    () => buildEnvironmentEvidence(bgActive && followState.status === 'working' ? [followState.blocks] : []),
    [bgActive, followState.blocks, followState.status],
  )
  const environmentEvidence = useMemo(
    () => mergeEnvironmentEvidence(historicalEvidence, localEvidence, followedEvidence),
    [historicalEvidence, localEvidence, followedEvidence],
  )
  // MessageRow er memoiseret, men et nyt config-objekt ved hver elapsed-tick
  // tvang ALLE gemte beskeder i lange code-samtaler til at rendere igen.
  const config = useMemo(
    () => (settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined),
    [settings?.apiBaseUrl, settings?.authToken], // eslint-disable-line react-hooks/exhaustive-deps
  )

  // Baggrundsjob: panelet henter selv naar det er aabent. HER hentes kun
  // TAELLEREN, saa ikonet kan sige om noget koerer uden at man skal aabne det.
  const [jobsOpen, setJobsOpen] = usePersistedState('jarvis-desk:panel:jobs', false)
  // Taelleren for koerende job. Den stod paa ikonet i header-rækken indtil
  // 4/12-2026, hvor indgangen flyttede i «⋯»-menuen — tallet følger med og
  // står nu i menupunktets tekst, så informationen ikke forsvandt med ikonet.
  const [koerendeJobs, setKoerendeJobs] = useState(0)
  const [changesOpen, setChangesOpen] = usePersistedState('jarvis-desk:panel:changes', false)
  // Jarvis' browser. Den kom med i chat-fladen 21/9 og blev glemt her —
  // samme hoejre-stak, samme plads i raekken, saa de to flader ikke skilles ad.
  const [browserOpen, setBrowserOpen] = usePersistedState('jarvis-desk:panel:browser', false)
  // Jarvis' desktop (5/11-2026). Bygget til chat-fladen og glemt her — samme
  // fejl som browseren 21/9: samme stak, samme plads i rækken.
  const [desktopOpen, setDesktopOpen] = usePersistedState('jarvis-desk:panel:desktop', false)
  // 3/10-2026: artifact, plan og pr — de tre sidste paneler. De blev afvist
  // statisk i `IKKE_I_DESK`, men komponenterne fandtes hele tiden.
  const [artifactsOpen, setArtifactsOpen] = usePersistedState('jarvis-desk:panel:artifacts', false)
  const [plansOpen, setPlansOpen] = usePersistedState('jarvis-desk:panel:plans', false)
  const [prOpen, setPrOpen] = usePersistedState('jarvis-desk:panel:pr', false)
  const [agentsOpen, setAgentsOpen] = usePersistedState('jarvis-desk:panel:agents', false)
  const [usagesOpen, setUsagesOpen] = usePersistedState('jarvis-desk:panel:usages', false)
  // Sideopgaver (8/10-2026) — samme rude som i chatten, samme grund: Bjørn
  // havde intet sted at se dem, og krydset i kortet afskrev dem permanent.
  const [sideOpgaveOpen, setSideOpgaveOpen] = usePersistedState('jarvis-desk:panel:sideopgaver', false)
  // Share-dialogen er en FORM endnu (4/12-2026) — den viser privat/offentlig,
  // men ingen af dem er koblet op. Åbnes fra «⋯»-menuen.
  const [shareOpen, setShareOpen] = useState(false)
  // Opret-sideopgave-boksen. `null` = lukket; en streng = åben med den tekst
  // der stod efter `/side` (tom streng naar den aabnes fra miljoe-feltet).
  const [nySideOpgave, setNySideOpgave] = useState<string | null>(null)
  // Bumpes naar en opgave er oprettet, saa panelet henter igen MED DET SAMME i
  // stedet for at vente paa sin 8-sekunders poll. Feedback paa en handling man
  // lige har gjort skal ikke komme fra en timer.
  const [sideOpgaveRefresh, setSideOpgaveRefresh] = useState(0)
  const [aendredeFiler, setAendredeFiler] = useState(0)
  const [fokusFil, setFokusFil] = useState('')
  const [fuldRude, setFuldRude] = useState<'' | 'env' | 'terminal' | 'files' | 'changes' | 'jobs' | 'browser' | 'desktop' | 'sideopgaver'>('')
  const workspaceBodyRef = useRef<HTMLDivElement>(null)

  useEffect(() => paaAendringsFokus((sti) => {
    setFokusFil(sti)
    setChangesOpen(true)
  }), [])

  // Jarvis' desk-værktøjer (Claude Desktops ccd_view, 19/9-2026) — nu med
  // selvstændige Terminal- og Filer-paneler i den fælles DeskDock.
  const skaermNu = useRef({ changesOpen, jobsOpen, filesOpen, terminalOpen, browserOpen, desktopOpen, artifactsOpen, plansOpen, prOpen })
  skaermNu.current = { changesOpen, jobsOpen, filesOpen, terminalOpen, browserOpen, desktopOpen, artifactsOpen, plansOpen, prOpen }
  useEffect(() => {
    if (!sessionId) return
    return registrerSkaerm({
      sessionId,
      flade: 'code',
      aabne: () => {
        const t = skaermNu.current
        return [
          t.changesOpen && 'diff', t.jobsOpen && 'tasks',
          t.filesOpen && 'file', t.terminalOpen && 'terminal',
          t.browserOpen && 'browser',
          t.desktopOpen && 'desktop',
          t.artifactsOpen && 'artifact', t.plansOpen && 'plan', t.prOpen && 'pr',
        ].filter(Boolean) as string[]
      },
      vis: (p, a) => {
        if (p === 'diff') { setChangesOpen(true); if (a.path) visAendring(a.path); return null }
        if (p === 'tasks') { setJobsOpen(true); return null }
        if (p === 'file') {
          if (!a.path) return '`path` er påkrævet for fil-panelet.'
          setFilesOpen(true)
          setHighlightPath(' ')
          requestAnimationFrame(() => setHighlightPath(a.path!))
          return null
        }
        if (p === 'browser') { setBrowserOpen(true); return null }
        if (p === 'desktop') { setDesktopOpen(true); return null }
        if (p === 'terminal') { setTerminalOpen(true); return null }
        if (p === 'artifact') { setArtifactsOpen(true); return null }
        if (p === 'plan') { setPlansOpen(true); return null }
        if (p === 'pr') { setPrOpen(true); return null }
        return `Ukendt panel: ${p}`
      },
      luk: (p) => {
        const rude = p === 'diff' ? 'changes' : p === 'tasks' ? 'jobs' : p === 'browser' ? 'browser' : p === 'desktop' ? 'desktop' : p === 'file' ? 'files' : p === 'terminal' ? 'terminal' : ''
        if (rude) setFuldRude((v) => (v === rude ? '' : v))
        if (p === 'diff') setChangesOpen(false)
        else if (p === 'tasks') setJobsOpen(false)
        else if (p === 'file') setFilesOpen(false)
        else if (p === 'terminal') setTerminalOpen(false)
        else if (p === 'browser') setBrowserOpen(false)
        else if (p === 'desktop') setDesktopOpen(false)
        else if (p === 'artifact') setArtifactsOpen(false)
        else if (p === 'plan') setPlansOpen(false)
        else if (p === 'pr') setPrOpen(false)
        return null
      },
    })
  }, [sessionId]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!config) return
    let levende = true
    const tik = () => {
      if (document.hidden) return
      if (!maaPolle('kode-jobs', 15_000)) return  // ro.ts
      // Samtalen sendes med (8/10-2026), som i panelet og i chat-fladen.
      // Kilden var `/api/processes`, som kun kender serverens supervisor og
      // derfor hverken kunne filtrere eller se værktøjskald og agenter — så
      // tælleren i headeren og panelet under den kunne vise forskellige tal
      // for den SAMME samtale. Bjørn: «baggrundsjobs panel i desk skal osse
      // være sessions bestemt».
      listJobs(config, false, sessionId)
        .then((s) => { if (levende) setKoerendeJobs(s.jobs.filter((x) => x.status === 'running').length) })
        .catch(() => { /* stille — et tal der mangler er bedre end en fejl i headeren */ })
    }
    tik()
    const id = setInterval(tik, 15_000)
    return () => { levende = false; clearInterval(id) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  // Context-ring: hent autocompact-tærsklen (samme som chat).
  useEffect(() => {
    if (!config) return
    getContextInfo(config).then((r) => setCompactAt(r.compact_at)).catch(() => setCompactAt(0))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken])

  // Backend-autoritativt transcript-fyld + overhead + compacting-status (samme som ChatView).
  useEffect(() => {
    if (!config || !sessionId) { setContextTokens(0); setOverheadTokens(0); setModelWindow(0); setLastCompactAt(''); setCompacting(false); setCompactions([]); return }
    let alive = true
    const poll = () => getContextUsage(config, sessionId, gauge.provider, gauge.model)
      .then((r) => {
        if (!alive) return
        setContextTokens(r.tokens || 0); setCompactAt(r.effective || r.compact_at || 0)
        setOverheadTokens(r.overhead_tokens || 0); setModelWindow(r.model_window || 0)
        setLastCompactAt(r.last_compact_at || ''); setCompacting(!!r.compacting)
        setCompactions(r.compactions ?? [])
          // En ny komprimerings-markoer er landet: hent beskederne, saa den
          // staar paa skaermen uden manuel opdatering (Bjoern 18/9-2026).
          // Ref'en er pr. session og overlever at effekten genstarter — det
          // goer den netop naar `compacting` slaar om, dvs. i det oejeblik
          // markoeren lander.
          if (komprRef.current.sid !== sessionId) komprRef.current = { sid: sessionId, v: null }
          if (r.last_compact_at !== undefined) {
            if (skalGenhente(komprRef.current.v, r.last_compact_at)) void sessions.refresh()
            komprRef.current.v = r.last_compact_at
          }
      })
      .catch(() => { /* behold sidste kendte */ })
    poll()
    const id = setInterval(() => {
      if (!maaPolle('kode-kontekst', 6000, compacting)) return  // ro.ts
      poll()
    }, compacting ? 1200 : 6000)
    return () => { alive = false; clearInterval(id) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId, stream.status, compacting, gauge.provider, gauge.model])

  // Manuel compaction (Claude-Code /compact). Udløser samme motor NU.
  const triggerManualCompact = async (focus: string) => {
    if (!config || !sessionId) return
    setCompacting(true)  // optimistisk → liveness-pausen tænder straks
    try { await compactNow(config, sessionId, focus) } catch { /* pollen forliger */ }
  }

  // Opfang /compact FØR den sendes som en normal besked (ellers "tænker" modellen bare).
  const online = useOnline()
  // Spol tilbage + fortryd (Claude Desktop §8). Fortryd lukker ved næste besked.
  const tilbage = useTilbagespol({ config: config, sessionId, genindlaes: () => sessions.refresh() })
  useEffect(() => { tilbage.glem() }, [sessionId]) // eslint-disable-line react-hooks/exhaustive-deps

  // Runnet lever paa serveren ogsaa under reconnecting/hung (status = override ?? reducer).
  const runLever = stream.status === 'working' || stream.status === 'reconnecting' || stream.status === 'hung'
  const steerRunId = stream.activeRunId ?? followState.activeRunId ?? bgRunId
  const koe = useSendeKoe({
    sessionId: sessionId ?? null, arbejder: runLever, online, send: (t, o) => doSend(t, o),
    // «Send nu» midt i et run: serverens steer samler beskeden op ved næste
    // runde-grænse, så den afbryder ikke turen (Bjørn 3/10-2026).
    steer: async (text) => {
      const runId = steerRunId
      if (!settings || !runId) throw new Error('Venter på run-id. Prøv igen om lidt.')
      await steerRun({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }, runId, text)
    },
    kanSteer: !!steerRunId,
  })
  const handleSend = (text: string, opts: ComposerSendOpts) => {
    const t = text.trim()
    if (/^\/compact(\s|$)/i.test(t)) {
      void triggerManualCompact(t.replace(/^\/compact\s*/i, '').trim())
      return
    }
    // Under et svar (eller offline) lægges beskeden i kø — som ChatView.
    // Før startede den en ny kørsel oven i den der kørte (19/9-2026).
    koe.sendEllerKoe(text, opts)
  }

  // Persistér workspace-valget ved enhver ændring.
  useEffect(() => {
    try {
      localStorage.setItem('jarvis-desk:code-ws', JSON.stringify({ kind, root, wsPath }))
    } catch { /* localStorage utilgængelig — ignorér */ }
  }, [kind, root, wsPath])

  // Jarvis-styret highlight (open_ui_panel panel="file_tree"): vis server-repoet
  // (owner) + åbn fil-træet + scroll-til filen. Stien er repo-relativ.
  // Jarvis-styret highlight (open_ui_panel panel="file_tree"):
  // scope='repo' (default): highlight i serverens repo.
  // scope='workstation': highlight i brugerens lokale workspace.
  // Hvis intet workspace er valgt, forsøg at bede brugeren valge via pickFolder-bridge.
  useEffect(() => onHighlight((p, scope) => {
    if (scope === 'workstation' && canUseLocalWorkspace) {
      setKind('workstation')
      if (wsPath) {
        setFilesOpen(true)
        setHighlightPath(' ')
        requestAnimationFrame(() => setHighlightPath(p))
      } else {
        // Intet workspace valgt — forsøg pickFolder
        const bridge = (window as unknown as { jarvisDesk?: { pickFolder?: () => Promise<string | null> } }).jarvisDesk
        if (bridge?.pickFolder) {
          bridge.pickFolder().then((folder) => {
            if (folder) {
              setWsPath(folder)
              setFilesOpen(true)
              setHighlightPath(' ')
              requestAnimationFrame(() => setHighlightPath(p))
            }
          })
        }
      }
    } else {
      // scope='repo' (default): nuvarende adfaerd
      setKind('container')
      if (isOwner) setRoot('repo')
      setFilesOpen(true)
      setHighlightPath(' ')
      requestAnimationFrame(() => setHighlightPath(p))
    }
  }), [isOwner, canUseLocalWorkspace])

  // 27/10-2026: et klik på en reference i markdown (`side-…`, `asg-…`,
  // `run-…`) skal åbne det panel der viser den. Panelerne ejes af lokal state
  // her, så de kan ikke åbnes udefra — visningen må selv lytte. Se
  // lib/refAabn.ts (useRefPanelLytting), som ChatView bruger identisk.
  const aabnSideOpgavePanel = useCallback(() => setSideOpgaveOpen(true), [setSideOpgaveOpen])
  const aabnJobsPanel = useCallback(() => setJobsOpen(true), [setJobsOpen])
  useRefPanelLytting({ sideopgave: aabnSideOpgavePanel, jobs: aabnJobsPanel })
  const effRoot = kind === 'container' ? root : wsPath
  const ready = !!effRoot // workstation kræver at en mappe er valgt

  // Autoscroll + scroll-til-bund-pil (som chat).
  const transcriptRef = useRef<HTMLDivElement>(null)

  // ── Cross-device live (porteret 1:1 fra ChatView) ──────────────────────────
  // Code mode skal lyse op PRÆCIS som Chat mode når mobilen tager over: header-
  // spinner, token-tæller og live-transcript i SELVE viewet — ikke en popup ved
  // siden af. Mekanik: poll active-runs (6s-latch så korte runs ikke forsvinder
  // mellem to polls) → bgActive; følg /live → followState (token-stream); hent den
  // persisterede besked ind via sessions.refresh under+efter runnet.
  // (bgActive/followState/followCtrlRef deklareres tidligere — miljø-feltet
  // bruger dem allerede.)
  // Egen sekund-tæller til liveness-linjen: stream.elapsedMs er 0 ved et cross-
  // device run (vi streamer ikke selv), så den ville stå på 00:00. Tæl fra da
  // bgActive blev sat.
  const [bgElapsedMs, setBgElapsedMs] = useState(0)
  const bgStartRef = useRef(0)
  useEffect(() => {
    if (!bgActive) { setBgElapsedMs(0); return }
    bgStartRef.current = Date.now()
    setBgElapsedMs(0)
    const t = setInterval(() => setBgElapsedMs(Date.now() - bgStartRef.current), 1000)
    return () => clearInterval(t)
  }, [bgActive])
  useEffect(() => {
    if (!settings || !sessionId) { setBgActive(false); return }
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    let cancelled = false
    let cooldown = 0
    let bgUntil = 0
    const tick = () => {
      // Ingen kigger → sjældnere (ro.ts). Fuld fart mens vi streamer eller
      // lige har set et baggrunds-run.
      // Se ChatView: et synligt vindue i ro opdager stadig en vækning hurtigt (12/11-2026).
      if (!maaPolle('kode-aktive-runs', 1500, {
        fuldFart: stream.status === 'working' || Date.now() < bgUntil,
        loftSynligMs: AKTIVE_RUNS_LOFT_SYNLIG_MS,
      })) return
      void getActiveRunSessions(cfg)
        .then((runs) => {
          if (cancelled) return
          const currentRun = runs.find((run) => run.session_id === sessionId)
          const serverHasRun = !!currentRun
          const active = serverHasRun && stream.status !== 'working'
            && (!currentRun?.run_id || currentRun.run_id !== stream.activeRunId)
          setBgRunId(active ? currentRun?.run_id || null : null)
          if (active) bgUntil = Date.now() + 6000
          setBgActive(active || Date.now() < bgUntil)
          if (active) { cooldown = 3; void sessions.refreshMessages() }
          else if (cooldown > 0) { cooldown -= 1; void sessions.refreshMessages() }
          else if (stream.status !== 'working') { void sessions.refreshMessages() }
        })
        .catch(() => { /* behold sidste — ingen flicker */ })
    }
    tick()
    const id = setInterval(tick, 1500)
    return () => { cancelled = true; clearInterval(id) }
  }, [settings, sessionId, stream.status, stream.activeRunId])
  useEffect(() => {
    if (!bgActive || !sessionId || !settings) return
    if (followCtrlRef.current) return // følger allerede
    // Nyt run i sessionen = frisk chance. Samme run = tælleren fortsætter, så
    // en række der aldrig bliver terminal ikke kan holdes i live af os selv.
    if (followSidsteRunRef.current !== bgRunId) {
      followSidsteRunRef.current = bgRunId
      followForsoegRef.current = 0
    }
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    let alive = true
    let stopped = false
    let retryTimer: ReturnType<typeof setTimeout> | null = null
    // Abonnementet er bundet til bgRunId: et andet id end det followState
    // sidst viste er en NY tur og må ikke arve forrige turs blokke/lås.
    // Uden dette læste reduceren det nye run-id som en RUNDE i samme tur, og
    // ny tekst blev lagt oven i den forrige besked (Bjørn 16/11-2026).
    if (bgRunId) followDispatch({ type: 'system_event', kind: 'follow_start', payload: { run_id: bgRunId } } as never)
    followCtrlRef.current = followRun(
      cfg, sessionId,
      (ev) => {
        if (!alive) return
        if (ev.type === 'message_stop') stopped = true
        // Ægte fremgang: nulstil genstarts-loftet. Pings tæller ikke — de er
        // keepalive og beviser ikke at runnet rører sig.
        if (ev.type !== 'ping') followForsoegRef.current = 0
        // Akkumulér tool_use på EVENT-niveau (uafhængigt af blocks-reset pr. tur)
        // så miljø-feltet fanger ALLE tool-kald i et agentisk mobil-run.
        if (ev && ev.type === 'content_block_start') {
          const cb = (ev as { content_block?: { type?: string; name?: string; input?: Record<string, unknown> } }).content_block
          if (cb && cb.type === 'tool_use') {
            setBgTools((prev) => [...prev, { name: cb.name || '', input: cb.input || {} }].slice(-50))
          }
        }
        followDispatch(ev)
      },
      (reason) => {
        if (!alive) return
        followCtrlRef.current = null
        setTimeout(() => { void sessions.refresh() }, 600)
        setTimeout(() => { void sessions.refresh() }, 2000)
        // En tabt passiv SSE må ikke stå stille resten af runnet. Et normalt
        // message_stop afventer næste run-id; et netværksbrud prøver igen —
        // men kun indtil loftet, ellers blev hver fejl til en ny `followRun`
        // med et nulstillet `attempt`, altså en løkke uden ende.
        if (reason === 'error' && !stopped && bgRunId) {
          if (followForsoegRef.current >= MAX_FOLLOW_GENSTART) return
          followForsoegRef.current += 1
          retryTimer = setTimeout(() => setFollowRetry((n) => n + 1), 1000)
        }
      },
      bgRunId,
    )
    return () => {
      alive = false
      if (retryTimer) clearTimeout(retryTimer)
      followCtrlRef.current?.abort()
      followCtrlRef.current = null
    }
  }, [bgActive, bgRunId, followRetry, sessionId, settings])

  // Retain the live row while its unchanged pacer catches up after stream stop.
  const [pacedRunId, setPacedRunId] = useState<string | null>(null)
  const markerSvarPacet = useCallback(() => {
    if (stream.activeRunId) setPacedRunId(stream.activeRunId)
  }, [stream.activeRunId])
  const levendeBlokke = liveBlokke(stream)
  const pacing = svarPacingGate({
    status: stream.status,
    activeRunId: stream.activeRunId,
    pacedAnswerRunId: pacedRunId,
    harSlutblok: levendeBlokke.some(b => b?.type === 'text' && b.text.length > 0),
    finalAnswerStarted: stream.finalAnswerStarted,
    levendeTekst: normaliseretTekst(levendeBlokke),
    harLevendeIndhold: levendeBlokke.some(b => !!b && (b.type !== 'text' || b.text.length > 0)),
  })
  const afslutterSvarPacing = pacing.afslutterSvarPacing
  const scroll = useChatScroll(transcriptRef, {
    arbejder: stream.status === 'working',
    aktiv: stream.status === 'working' || bgActive || followState.status === 'working',
    pacer: afslutterSvarPacing,
    glid: true,
  })
  const { melder } = scroll

  useEffect(() => { if (sessionId) sessions.select(sessionId) }, [sessionId])

  // PERSISTENT storyboard (Bjørn 2. jul: "hver gang appen genstartes så nulstilles
  // historikken"): chat lander bevidst på greeting-skærm ved opstart (activeId=null),
  // men code mode er et vedvarende storyboard — det skal GENOPTAGE sidste kode-session.
  // Vi husker sidste kode-sessions-id i sin EGEN nøgle (rører ikke chats greeting-
  // adfærd) og gen-vælger den når session-listen er loaded ved mount. Stats/tool-
  // historik hænger på sessionId, så det følger med tilbage.
  const LAST_CODE_KEY = 'jarvis-desk:lastCodeSession'
  useEffect(() => {
    if (sessionId) { try { localStorage.setItem(LAST_CODE_KEY, sessionId) } catch { /* ignore */ } }
  }, [sessionId])
  const restoredCode = useRef(false)
  useEffect(() => {
    if (restoredCode.current || sessionId) return
    if (sessions.sessions.length === 0) return // liste endnu ikke loaded
    let last: string | null = null
    try { last = localStorage.getItem(LAST_CODE_KEY) } catch { /* ignore */ }
    if (last && sessions.sessions.some((s) => s.id === last)) {
      restoredCode.current = true
      sessions.select(last)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessions.sessions, sessionId])

  // Reconcile assistant-svar ind i transcript når et run slutter (som chat).
  useLayoutEffect(() => {
    if (stream.status === 'done' && stream.blocks.length > 0
        && reconciledForRun.current !== stream.activeRunId) {
      reconciledForRun.current = stream.activeRunId
      sessions.reconcile({
        id: `a-${stream.activeRunId ?? Date.now()}`,
        role: 'assistant',
        run_id: stream.activeRunId ?? undefined,
        content: stream.blocks,
        created_at: new Date().toISOString(),
        parent_id: null,
      })
      setGitRefresh((k) => k + 1) // Jarvis kan have ændret filer → opdater git-chip
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream.status])

  // Trusted-folder gate: tjek om det valgte workspace er betroet (skrive/exec).
  useEffect(() => {
    if (!config || !ready) { setTrusted(ready ? null : true); return }
    let cancelled = false
    setTrusted(null)
    getWorkspaceTrust(config, kind, effRoot)
      .then((t) => { if (!cancelled) setTrusted(t) })
      .catch(() => { if (!cancelled) setTrusted(false) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, effRoot, config?.apiBaseUrl, config?.authToken])
  const trustFolder = async () => {
    if (!config || !ready) return
    try {
      const t = await setWorkspaceTrust(config, kind, effRoot, true)
      setTrusted(t)
    } catch { /* lad banneret blive — brugeren kan prøve igen */ }
  }

  const choosePath = async () => {
    const p = await pickFolder()
    if (p) { setKind('workstation'); setWsPath(p) }
  }

  const doSend = async (text: string, opts: ComposerSendOpts) => {
    tilbage.glem() // fortryd lukker ved næste besked (Claude Desktop §8)
    if (!ready) return
    let sid = sessionId ?? sessions.activeId
    if (!sid) sid = (await sessions.create('Kode-session', 'code')).id
    const message = text.trim() || opts.attachments.map((a) => a.name).join(', ') || 'Vedhæftet'
    const imageBlocks = opts.attachments
      .filter((a) => a.isImage && a.src)
      .map((a) => ({ type: 'image' as const, src: a.src as string, alt: a.name }))
    sessions.appendOptimistic({
      id: `u-${Date.now()}`,
      role: 'user',
      content: [
        ...(text.trim() ? [{ type: 'text' as const, text }] : []),
        ...imageBlocks,
        ...(!text.trim() && imageBlocks.length === 0 ? [{ type: 'text' as const, text: message }] : []),
      ],
      created_at: new Date().toISOString(),
      parent_id: null,
    })
    stream.send(message, {
      ...(opts.timing ? { timing: opts.timing } : {}),
      ...(opts.voiceAccepted ? { voiceAccepted: opts.voiceAccepted } : {}),
      sessionId: sid,
      approvalMode: opts.permission,
      attachmentIds: opts.attachments.map((a) => a.id),
      mode: 'code',
      workspaceKind: kind,
      workspaceRoot: effRoot,
      model: opts.model,
      providerChoice: opts.providerChoice,
      thinkingMode: opts.thinkingMode,
      planMode: opts.planMode,
    })
  }

  // Auto-continue: efter et godkendt mode/permission-skift gen-sendes den
  // oprindelige besked her, så Jarvis fortsætter sømløst i code mode.
  //
  // KRITISK timing-gate (2026-06-17): re-send'et MÅ ikke fyre mens det
  // oprindelige chat-run stadig kører. Kortet kan klikkes før Jarvis når
  // message_stop; fyrer vi da, POSTer vi et nyt run i SAMME session mens det
  // gamle stadig er aktivt server-side → visible_runs' same-session-guard
  // midway-nudge'r det nye run (yielder intet) → SSE lukker uden message_stop
  // → klienten viser "Forbindelse afbrudt" efter ~60 tokens (det gamle runs
  // hale). Vent til status forlader 'working' (gammelt run unregistreres
  // synkront i sit finally) — så tager guarden "clear & proceed fresh"-stien.
  useEffect(() => {
    if (!stream.autoContinue || !ready || stream.status === 'working') return
    const msg = stream.consumeAutoContinue()
    if (!msg) return
    const prefs = readModelPrefs()
    const sendModel = isOwner ? prefs.model : (prefs.model === 'pro' ? 'pro' : 'standard')
    const sendProvider = isOwner ? prefs.providerChoice : ''
    void doSend(msg, {
      planMode: false,
      permission,
      attachments: [],
      model: sendModel,
      providerChoice: sendProvider,
      thinkingMode: readThinkingMode(),
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream.autoContinue, ready, stream.status])

  // Gensend en tidligere bruger-besked (sparer copy-paste). Rolle-bevidst model
  // som auto-continue: owner bruger egne prefs, member tvinges til standard/pro.
  const resend = (text: string) => {
    const prefs = readModelPrefs()
    const sendModel = isOwner ? prefs.model : (prefs.model === 'pro' ? 'pro' : 'standard')
    const sendProvider = isOwner ? prefs.providerChoice : ''
    void doSend(text, {
      planMode: false, permission, attachments: [],
      model: sendModel, providerChoice: sendProvider,
      thinkingMode: readThinkingMode(),
    })
  }

  // Et levende pause_and_ask-run kan ikke afslutte før svaret kommer. Send
  // derfor direkte ind i run'et; den almindelige sendekø ville først blive
  // tømt efter afslutningen og dermed låse begge sider fast.
  const pauseSvarRef = useRef<(svar: string) => void>(() => {})
  pauseSvarRef.current = (svar) => {
    const runId = stream.activeRunId
    if (runId) {
      if (!config) return
      void steerRun(config, runId, svar)
      return
    }
    resend(svar)
  }
  useEffect(() => onPauseSvar((svar) => pauseSvarRef.current(svar)), [])
  // Krydset på pause_and_ask — se ChatView. Et levende run skal have besked,
  // ellers venter det for evigt og composeren låser; uden aktivt run sendes intet.
  const pauseLukRef = useRef<() => void>(() => {})
  pauseLukRef.current = () => {
    const runId = stream.activeRunId
    if (!runId || !config) return
    void steerRun(config, runId, 'Lukket uden svar — fortsæt som du vurderer bedst.')
  }
  useEffect(() => onPauseLuk(() => pauseLukRef.current()), [])

  const trustBanner = trusted === false ? (
    <div className="trust-banner">
      <Lock size={14} />
      <span><strong>{effRoot}</strong> er ikke betroet — J.A.R.V.I.S. kan læse, men ikke skrive eller køre kommandoer her.</span>
      <button type="button" className="trust-btn" onClick={trustFolder}>
        <ShieldCheck size={13} /> Stol på mappen
      </button>
    </div>
  ) : null

  const workspaceSelector = (
    <div className="codeview-empty-ws">
      <div className="codeview-kind">
        <button type="button" className={kind === 'container' ? 'active' : ''} onClick={() => setKind('container')}>{serverLabel}</button>
        {canUseLocalWorkspace && <button type="button" className={kind === 'workstation' ? 'active' : ''} onClick={() => setKind('workstation')}>Min computer</button>}
      </div>
      {kind === 'container' ? (
        serverRoots.length > 1 ? (
          <select value={root} onChange={(e) => setRoot(e.target.value)}>
            {serverRoots.map((r) => <option key={r} value={r}>{ROOT_LABELS[r] ?? r}</option>)}
          </select>
        ) : (
          <span className="codeview-toolbar-label">{ROOT_LABELS[serverRoots[0]] ?? serverRoots[0]}</span>
        )
      ) : (
        <button type="button" className="codeview-pick" onClick={choosePath} title={wsPath || 'Vælg mappe'}>
          <FolderOpen size={13} />
          <span className="path">{wsPath || 'Vælg mappe…'}</span>
        </button>
      )}
    </div>
  )

  // Samtale-mode ogsaa i code-mode. Bjoern 18/9-2026: «send i composer mangler
  // stadig wave ikon med samtale mode» — den var kun wiret i ChatView, saa i
  // code-mode var der ingen boelge overhovedet.
  const voiceCamera = useRef<HTMLInputElement>(null)
  const voicePlan = useRef(false)
  const voice = useVoiceConversation(config, {
    account:auth?.canonical_user_id || auth?.user_id || undefined,
    scope:'code',
    status: stream.status, blocks: stream.blocks, runId: stream.activeRunId,
    sessionId, turnSession: stream.turSessionId, workingStep: stream.workingStep,
    busy: !ready || bgActive || followState.status === 'working' || !!koe.items.length,
    blocked: !!(stream.pendingApproval || (sessionId && stream.pendingApprovals?.[sessionId])),
    sendMessage: (text, voiceAccepted) => {
      const prefs = readModelPrefs()
      return doSend(text, {
        voiceAccepted, planMode: voicePlan.current, permission, attachments: [],
        model: isOwner ? prefs.model : (prefs.model === 'pro' ? 'pro' : 'standard'),
        providerChoice: isOwner ? prefs.providerChoice : '', thinkingMode: readThinkingMode(),
      })
    },
  })

  // Sideopgave-kortet (CC's «Suggested task»). Worktree kun når der er en
  // mappe at lave den i (Min computer) — serverens arbejdsområder er ikke stier.
  const sideCfg = config ?? null
  const sideWs = { workspaceKind: kind, workspaceRoot: effRoot }
  const sideHandlinger: SideOpgaveHandlinger = {
    startLokalt: async (t) => {
      if (!sideCfg) return undefined
      const sid = await startSideOpgave(sideCfg, t, { kind: 'code', ...sideWs, arvFra: sessionId })
      await sessions.refresh()
      sessions.select(sid)
      return sid
    },
    baggrund: async (t) => {
      if (!sideCfg) return undefined
      const sid = await startSideOpgave(sideCfg, t, { kind: 'code', ...sideWs, arvFra: sessionId })
      void sessions.refresh()
      return sid
    },
    // «Løs her» kører i den AKTUELLE samtale — den er arbejdet.
    loesHer: (t) => {
      const prefs = readModelPrefs()
      void doSend(t.prompt, {
        planMode: false, permission, attachments: [],
        model: prefs.model, providerChoice: prefs.providerChoice, thinkingMode: readThinkingMode(),
      })
      return sessionId ?? undefined
    },
    ...(kind === 'workstation' && effRoot ? {
      worktree: async (t) => {
        if (!sideCfg) return undefined
        const sti = await worktreeTilOpgave(sideCfg, effRoot, t)
        setWsPath(sti)
        const sid = await startSideOpgave(sideCfg, t, { kind: 'code', workspaceKind: 'workstation', workspaceRoot: sti, arvFra: sessionId })
        await sessions.refresh()
        sessions.select(sid)
        return sid
      },
    } : {}),
  }

  // De generelle status-badges bliver ved foden. Anden-enhed-mærket er derimod
  // flyttet til headeren nedenfor: når det kommer og går, må det ikke ændre
  // composerens højde eller skubbe transcriptet.
  const badges = (
    <>
      {DESK_CHROME.centralBadge && <CentralBadge config={config} isOwner={isOwner} />}
      {DESK_CHROME.peakBadge && config && <PeakBadge config={config} />}
      {DESK_CHROME.headerConnection && config && <ConnectionPill config={config} />}
    </>
  )

  const composer = (
    <>
    <VoiceConversation {...voice} code sessionId={sessionId} camera={voiceCamera} />
    <Composer
      // 4/12-2026 (Bjørn): «sluk lige for contekts ringen i composer. den er
      // daekket af den i environtment panelet». Ringen findes allerede i
      // miljø-feltet, saa den samme maaling stod to steder i samme flade.
      visKontekstRing={false}
      streaming={runLever || bgActive || followState.status === 'working'}
      onSend={handleSend}
      onVoice={plan=>{voicePlan.current=plan; voice.enter()}}
      voiceCamera={voiceCamera}
      voiceSupported={voice.supported}
      onStop={() => {
        // Mit eget svar har en lokal stream der kan afbrydes. Alt andet kører på
        // serveren: ram det præcist med run-id hvis vi kender det, ellers
        // (fallback) bed serveren stoppe sessionens aktive run.
        if (stream.status !== 'working') {
          // reconnecting/hung: den lokale SSE er død, men serverens run lever.
          if (runLever && stream.activeRunId && config) void cancelRun(config, stream.activeRunId)
          const runId = followState.activeRunId ?? bgRunId
          if (runId && config) { void cancelRun(config, runId); return }
          if (sessionId && config) { void cancelActiveRun(config, sessionId); return }
        }
        void stream.abort()
      }}
      model="deepseek-flash"
      config={config}
      getSessionId={async () => sessionId ?? sessions.activeId ?? (await sessions.create('Kode-session', 'code')).id}
      sessionId={sessionId}
      showPermissions={true}
      showPlanMode={true}
      contextTokens={contextTokens}
      onGauge={setGauge}
      overheadTokens={overheadTokens}
      compactAt={compactAt}
      compacting={compacting}
      onManualCompact={() => void triggerManualCompact('')}
      isOwner={isOwner}
      onOpenPrivacy={onOpenPrivacy}
      indsaet={tilbage.indsaet}
      draftKey="code"
      footerSlot={badges}
    />
    </>
  )

  const [figurVist, saetFigur] = useFigurVist()

  // Stabile handlinger til rækkerne — ellers holder MessageRow's memo aldrig,
  // og hele samtalen renderes om ved hver stream-opdatering (lib/stabileHandlinger).
  const resendStabil = useSenesteFn(resend)
  // Widget'ens svar-vej i code mode — samme som ChatView. Uden denne provider
  // rammer `jarvis.sendPrompt` fra en widget `null`, og klikket forsvinder
  // lydløst (målt 15/10-2026: ChatView havde den, CodeView havde ingen).
  const widgetPrompt = useCallback((markeretTekst: string) => {
    const t = markeretTekst.trim()
    if (t) resendStabil(t)
  }, [resendStabil])
  const pinFor = useRaekkeFn((id) => fastgjorte.skift(id))
  const rewindFor = useRaekkeFn((id) => void tilbage.spol(id))

  // Keep the active run until its existing pacing-complete callback fires.
  // CodeMessageRows preserves the same row when the server message takes over.
  const visLevendeTur = pacing.visLevendeTur

  const visibleMessages = sessions.messages.filter((m) => m.role === 'user' || m.role === 'assistant')
  // Pending approvals live above the composer; merge their history into the owning turn.
  const flettede = fletGodkendelser(sessions.messages)
  /* 6/12-2026 — `approval_request` er FJERNET, samme grund som i `ChatView`:
   * mens turen kører findes der ingen assistent-række at flette godkendelsen
   * ind i, så den stod uden for hovedets fold og hoppede ind i den da turen
   * blev skrevet. Se kommentaren i `ChatView` for den målte rækkefølge. */
  const transcriptMessages = synligeRaekker(flettede)
  // Suppress the saved copy while the local or cross-device live row owns the run.
  // A background subscription is not itself a visible row. In particular,
  // its six-second liveness grace period can outlast the local stream while
  // the follow stream has no blocks. Hiding the saved row in that gap makes
  // the entire answer disappear until the grace period expires.
  const followErLevende = !visLevendeTur && bgActive && followState.status === 'working'
    && !!followState.activeRunId && liveBlokke(followState).some(block =>
      !!block && (block.type !== 'text' || block.text.length > 0))
  const tegnerLevende = pacing.filterAktiv || followErLevende
  const aktivRunIdForVisning = pacing.filterAktiv ? stream.activeRunId
    : followErLevende ? followState.activeRunId : null
  const levendeTekstForVisning = visLevendeTur
    ? normaliseretTekst(liveBlokke(stream))
    // Faldback naar server-raekken endnu ikke baerer `run_id` (maalt 20/10).
    : followErLevende ? normaliseretTekst(liveBlokke(followState)) : ''
  const renderedTranscriptMessages = udenAktivRun(
    transcriptMessages, aktivRunIdForVisning, tegnerLevende,
    levendeTekstForVisning,
  )

  // Kun de seneste beskeder monteres; ældre hentes ind ved rulning (se `lib/vindueretHistorik.ts`).
  const vindue = useVindueretHistorik(renderedTranscriptMessages, sessionId ?? null, transcriptRef)

  const varighedForBesked = useMemo(() => {
    const ud = new Map<string, number>()
    let sidsteBruger: string | null = null
    for (const m of transcriptMessages) {
      if (m.role === 'user') { sidsteBruger = m.created_at; continue }
      if (m.role !== 'assistant') continue
      const sekunder = varighedFraTider(sidsteBruger, m.created_at)
      if (sekunder !== null) ud.set(m.id, sekunder)
    }
    return ud
  }, [transcriptMessages])
  const compactionById = new Map(compactions.map((c) => [c.marker_id, c]))
  // Keep the existing new-message marker and saved-rail pin anchors.
  const nyeFra = useNyeBeskeder(sessionId ?? null, visibleMessages.map((m) => m.id), scroll.atBottom)
  const fastgjorte = useFastgjorte(sessionId)
  const stemmer = useBeskedStemmer(config, sessionId)
  const stemStabil = useSenesteFn(stemmer.stem)
  const fladeStemmer = useFladeStemmer(config, sessionId)
  const fladeStemmerKanal = useMemo(
    () => ({ votes: fladeStemmer.votes, stem: fladeStemmer.stem }),
    [fladeStemmer.votes, fladeStemmer.stem],
  )
  const reaktioner = useBeskedReaktioner(config, sessionId, runLever, stream.liveReaktioner)
  const reaktionStabil = useSenesteFn(reaktioner.setReaction)
  // Reaktionen fra `react_to_message` bærer serverens `message-…`-id, men
  // turens brugerboble hedder `u-<ts>` indtil den er persisteret — Desk
  // henter ikke nye beskeder mens dens egen strøm kører. Uden dette opslag
  // landede emojiet først ved tur-slut (Bjørn 10/12-2026).
  const liveUdenMatch = useMemo(
    () => levendeReaktionForUkendtBesked(stream.liveReaktioner, sessions.messages.map((m) => m.id)),
    [stream.liveReaktioner, sessions.messages],
  )
  const chatFlow = useChatFlow()
  const railAnchors = useRailAnkre(
    settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : null,
    sessionId, sessions.messages, stream.status === 'idle', fastgjorte.pins,
  )

  // Nye beskeder: HVAD der skete meldes her — om der må flyttes på rullen afgør
  // koordinatoren. Code-mode husker sin session og skifter den sjældent, så der
  // er ingen ny-session-gren her; den findes i ChatView.
  useEffect(() => {
    melder('ny-besked')
  }, [visibleMessages.length, sessionId, melder])
  // The existing bottom anchor owns scrolling while live content grows and
  // while the saved message takes over the same mounted conversation row.

  const isEmpty =
    !sessionId ||
    (visibleMessages.length === 0 && stream.status === 'idle' && stream.blocks.length === 0 && !bgActive)

  // Remote control (5/12-2026): Desk ser alle sessioner, andre klienter kun de
  // delte — og standard er slukket. Er listen tom for en ikke-Desk klient i
  // CODE mode, er der intet at vise: ingen sessioner, ingen paneler, ingen
  // composer. Uden denne gren stod der tomme skaller tilbage der antydede
  // indhold bag sig (Bjørn 5/12-2026). `loading` og `loadFejl` skal med, ellers
  // paastaar vi at intet er delt mens vi stadig henter — eller efter en fejlet
  // hentning. Chat mode rammes ikke: filteret hoerer til code-fladen.
  const ingenSynligSession =
    !erDesk() && sessions.loading === false && !sessions.loadFejl
    && !sessions.sessions.some(erKodeSamtale)

  // Remote control slået FRA mens denne enhed havde samtalen åben (5/12-2026):
  // serveren svarer 404 på hentningen, og `SessionContext` stopper pollingen og
  // melder det her. Transcriptet bliver stående — et run der kører skal løbe
  // til ende — men composeren fjernes, for der kan ikke sendes noget til en
  // samtale klienten ikke længere har adgang til. Kun uden for Desk: dér er et
  // 404 en slettet samtale, ikke en deling der blev trukket tilbage.
  const ikkeDeltSession = !erDesk() && sessions.ikkeDelt

  // 4/12-2026 (Bjoern): «Code - /sti/project boer kune vaere sessions navnet».
  // Titlen bar foer workspace-stien, som om stien var samtalens navn. Stien
  // staar stadig i miljoe-panelet og i workspace-vaelgeren paa den tomme flade —
  // den hoerer ikke i titlen. Samme udledning som ChatView bruger.
  const aktivSession = sessions.sessions.find((s) => s.id === sessionId)
  const headerTitel = aktivSession?.title || 'Kode-session'

  const headerRight = (
    <div className="chatview-head-right">
      {DESK_CHROME.headerGit && config && ready && <GitChip config={config} kind={kind} root={effRoot} refreshKey={gitRefresh} />}
      {DESK_CHROME.headerHealth && <SystemHealth errors={stream.canonicalErrors} />}
      <AndenEnhedMaerke aktiv={bgActive && stream.status !== 'working'} />
      <StickyPrompt containerRef={transcriptRef} beskeder={visibleMessages} />
      <button
        type="button"
        className={`panel-toggle ${envOpen ? 'active' : ''}`}
        aria-label="Vis/skjul miljø-felt" title="Miljø"
        onClick={() => setEnvManual(!(envManual ?? envWide))}
      >
        <LayoutList size={15} />
      </button>
      <button
        type="button"
        className={`panel-toggle ${terminalOpen ? 'active' : ''}`}
        aria-label="Vis/skjul terminal" title="Terminal"
        onClick={() => setTerminalOpen((o) => !o)}
      >
        <Terminal size={15} />
      </button>
      <button
        type="button"
        className={`panel-toggle ${changesOpen ? 'active' : ''}`}
        aria-label="Vis/skjul ændringer" title="Ændringer"
        onClick={() => setChangesOpen((o) => !o)}
      >
        <Diff size={15} />
        {aendredeFiler > 0 && <span className="panel-toggle-taeller">{aendredeFiler}</span>}
      </button>
      <button
        type="button"
        className={`panel-toggle ${browserOpen ? 'active' : ''}`}
        aria-label="Vis/skjul Jarvis' browser" title="Jarvis' browser"
        onClick={() => setBrowserOpen((o) => !o)}
      >
        <Globe size={15} />
      </button>
      <button
        type="button"
        className={`panel-toggle ${filesOpen ? 'active' : ''}`}
        aria-label="Vis/skjul filer" title="Filer"
        onClick={() => setFilesOpen((o) => !o)}
      >
        <Folder size={15} />
      </button>
      {/* 4/12-2026 (Bjørn): «ikonerne før menu'en er mange ... den burde komme
          og hedde i denne rækkefølge: Environment panel -> Terminal -> Changes
          -> Browser -> Files — resten ind i menuen». Baggrundsjob, Tasks og
          Desktop stod her og gjorde rækken bred; de bor nu i «⋯»-menuen
          sammen med de øvrige flader, så rækken er de fem man bruger konstant. */}
      <HeaderMere
        valg={[
          { id: 'sideopgaver', navn: 'Tasks', ikon: <ListTodo size={14} />, aktiv: sideOpgaveOpen, onClick: () => setSideOpgaveOpen((o) => !o) },
          { id: 'baggrund', navn: koerendeJobs > 0 ? `Baggrundsjob (${koerendeJobs})` : 'Baggrundsjob', ikon: <SquareStack size={14} />, aktiv: jobsOpen, onClick: () => setJobsOpen((o) => !o) },
          { id: 'desktop', navn: "Jarvis' desktop", ikon: <Monitor size={14} />, aktiv: desktopOpen, onClick: () => setDesktopOpen((o) => !o) },
          ...(figurVist !== null ? [{ id: 'figur', navn: 'Jarvis-figuren på skrivebordet', ikon: <Bot size={14} />, aktiv: figurVist, onClick: () => saetFigur(!figurVist) }] : []),
          { id: 'agenter', navn: 'Agenter', ikon: <Bot size={14} />, aktiv: agentsOpen, onClick: () => setAgentsOpen((o) => !o) },
          { id: 'usages', navn: 'Usages', ikon: <Search size={14} />, aktiv: usagesOpen, onClick: () => setUsagesOpen((o) => !o) },
          { id: 'preview', navn: 'Preview', ikon: <PanelRight size={14} />, aktiv: panel.open, onClick: panel.toggle },
          { id: 'share', navn: 'Share session…', ikon: <Share2 size={14} />, onClick: () => setShareOpen(true) },
        ]}
      />
    </div>
  )

  // Tom/ny: simpel titel (vælgeren står stort i midten).
  const header = (
    <div className="chatview-head">
      <div className="chatview-head-left">
        <PresenceDot status={bgActive && stream.status !== 'working' ? 'working' : stream.status} />{' '}
        <span className="chat-title">{headerTitel}</span>
      </div>
      {headerRight}
    </div>
  )

  // Aktiv samtale: ALT i headeren i samme stil — workspace-vælgeren foldes ind
  // ved siden af titlen, så der ikke er en separat bar nedenunder der gentager
  // stien (Bjørn 2026-06-17).
  const headerActive = (
    <div className="chatview-head">
      <div className="chatview-head-left">
        <PresenceDot status={bgActive && stream.status !== 'working' ? 'working' : stream.status} />{' '}
        {/* Workspace-vaelgeren (Server / Min computer + sti) er taget UD af
            headeren 8/9-2026. Den er et valg man traeffer ÉN gang naar man
            starter en session — ikke en tilstand man aflaeser hele tiden — og
            den staar stadig stort midt paa den tomme skaerm hvor valget hoerer
            hjemme. Stien staar i miljoe-panelet. */}
        <span className="chat-title">{headerTitel}</span>
      </div>
      {headerRight}
    </div>
  )

  const skinneAaben = !ingenSynligSession && !ikkeDeltSession && (terminalOpen || filesOpen || jobsOpen || changesOpen || browserOpen || desktopOpen || artifactsOpen || plansOpen || prOpen || agentsOpen || usagesOpen || sideOpgaveOpen)
  // Miljø er nu fuldt uafhængig oversigtskolonne — åbning af Filer/Terminal/Browser/Ændringer/Baggrund
  // lukker eller skjuler ALDRIG Miljø.
  const miljoeVises = envOpen && !ingenSynligSession && !ikkeDeltSession
  const stackAaben = miljoeVises || skinneAaben

  const envNode = config && miljoeVises ? (
    <EnvironmentPanel
      config={config}
      kind={kind}
      root={effRoot}
      onVaelgMappe={canUseLocalWorkspace ? pickFolder : undefined}
      onVaelgWorkspace={canUseLocalWorkspace ? (v) => { setKind('workstation'); setWsPath(v.root) } : undefined}
      refreshKey={gitRefresh}
      working={stream.status === 'working' || bgWorking}
      kontekstTokens={gauge.tokens || contextTokens}
      overheadTokens={overheadTokens}
      komprimerVed={gauge.denominator || compactAt}
      modelWindow={modelWindow}
      compacting={compacting}
      lastCompactAt={lastCompactAt}
      onManualCompact={() => void triggerManualCompact('')}
      sessionId={sessionId}
      hasHistory={visibleMessages.length > 0}
      evidence={environmentEvidence}
      onOpenAgent={(agent) => panel.openTarget({ type: 'agent', agent, canMessage: true })}
      onOpenBackground={() => setJobsOpen(true)}
      onOpenSource={(source) => {
        const tool = source.toolUseId
          ? environmentEvidence.tools.find((item) => item.id === source.toolUseId)
          : undefined
        panel.openTarget({ type: 'source', source, tool })
      }}
      gitMissing={gitMissing}
      installingTool={installingTool}
      onInstallTool={onInstallTool}
      onOpretSideOpgave={() => setNySideOpgave('')}
      sideHandlinger={sideHandlinger}
      fuld={fuldRude === 'env'}
      onFuld={(f) => setFuldRude(f ? 'env' : '')}
      onClose={() => { setEnvManual(false); setFuldRude((v) => v === 'env' ? '' : v) }}
    />
  ) : null

  const toolPanels: DockToolPanel[] = []
  if (config && terminalOpen && ready) {
    toolPanels.push({
      id: 'terminal',
      node: (
        <TerminalPanel
          config={config}
          kind={kind}
          root={effRoot}
          fuld={fuldRude === 'terminal'}
          onFuld={(f) => setFuldRude(f ? 'terminal' : '')}
          onClose={() => { setTerminalOpen(false); setFuldRude((v) => v === 'terminal' ? '' : v) }}
        />
      ),
    })
  }
  if (config && filesOpen && ready) {
    toolPanels.push({
      id: 'files',
      node: (
        <FilesPanel
          config={config}
          kind={kind}
          root={effRoot}
          highlightPath={highlightPath || undefined}
          fuld={fuldRude === 'files'}
          onFuld={(f) => setFuldRude(f ? 'files' : '')}
          onOpenTerminal={() => setTerminalOpen(true)}
          onClose={() => { setFilesOpen(false); setFuldRude((v) => v === 'files' ? '' : v) }}
        />
      ),
    })
  }
  if (config && changesOpen) {
    toolPanels.push({
      id: 'changes',
      node: (
        <ChangesPanel
          config={config}
          onCount={setAendredeFiler}
          fokusFil={fokusFil}
          fuld={fuldRude === 'changes'}
          onFuld={(f) => setFuldRude(f ? 'changes' : '')}
          {...(kind === 'workstation' && wsPath ? { kilde: 'maskine' as const, rod: wsPath } : {})}
          onOpenFile={(path) => {
            setFilesOpen(true)
            setHighlightPath(' ')
            requestAnimationFrame(() => setHighlightPath(path))
          }}
          onClose={() => { setChangesOpen(false); setFuldRude((v) => v === 'changes' ? '' : v) }}
        />
      ),
    })
  }
  if (config && browserOpen) {
    toolPanels.push({
      id: 'browser',
      node: (
        <JarvisBrowserPanel
          config={config}
          aaben={browserOpen && (!fuldRude || fuldRude === 'browser')}
          fuld={fuldRude === 'browser'}
          onFuld={(f) => setFuldRude(f ? 'browser' : '')}
          onClose={() => { setBrowserOpen(false); setFuldRude((v) => v === 'browser' ? '' : v) }}
        />
      ),
    })
  }
  if (config && jobsOpen) {
    toolPanels.push({
      id: 'jobs',
      node: (
        <JobsPanel
          config={config}
          isOwner={isOwner}
          onCount={setKoerendeJobs}
          onOpenAgent={(agent) => panel.openTarget({ type: 'agent', agent, canMessage: true })}
          fuld={fuldRude === 'jobs'}
          onFuld={(f) => setFuldRude(f ? 'jobs' : '')}
          onClose={() => { setJobsOpen(false); setFuldRude((v) => v === 'jobs' ? '' : v) }}
          sessionId={sessionId}
        />
      ),
    })
  }
  if (config && desktopOpen) {
    toolPanels.push({
      id: 'desktop',
      node: (
        <DesktopPanel
          config={config}
          aaben={desktopOpen && (!fuldRude || fuldRude === 'desktop')}
          fuld={fuldRude === 'desktop'}
          onFuld={(f) => setFuldRude(f ? 'desktop' : '')}
          onClose={() => { setDesktopOpen(false); setFuldRude((v) => v === 'desktop' ? '' : v) }}
        />
      ),
    })
  }
  if (config && sideOpgaveOpen) {
    toolPanels.push({
      id: 'sideopgaver',
      node: (
        <SideOpgaveListe
          config={config}
          refreshKey={sideOpgaveRefresh}
          fuld={fuldRude === 'sideopgaver'}
          onFuld={(f) => setFuldRude(f ? 'sideopgaver' : '')}
          onClose={() => { setSideOpgaveOpen(false); setFuldRude((v) => v === 'sideopgaver' ? '' : v) }}
        />
      ),
    })
  }
  if (artifactsOpen) {
    toolPanels.push({
      id: 'artifacts',
      node: <ArtifactsPanel onOpenCode={() => {}} onClose={() => setArtifactsOpen(false)} />,
    })
  }
  if (config && plansOpen) {
    toolPanels.push({
      id: 'plans',
      node: <PlansPanel config={config} onClose={() => setPlansOpen(false)} />,
    })
  }
  if (config && prOpen) {
    toolPanels.push({
      id: 'pr',
      node: <PrPanel config={config} onClose={() => setPrOpen(false)} />,
    })
  }
  if (config && agentsOpen) {
    toolPanels.push({
      id: 'agents',
      node: <AgentPanel config={config} canMessage={isOwner} onClose={() => setAgentsOpen(false)} />,
    })
  }
  if (usagesOpen) {
    toolPanels.push({
      id: 'usages',
      node: (
        <UsagesPanel
          tools={environmentEvidence.tools}
          onOpenFile={(path) => {
            setFilesOpen(true)
            setHighlightPath(' ')
            requestAnimationFrame(() => setHighlightPath(path))
          }}
          onClose={() => setUsagesOpen(false)}
        />
      ),
    })
  }

  const skinne = config && stackAaben ? (
    <DeskDock
      envPanel={envNode}
      toolPanels={toolPanels}
      fuldRude={fuldRude}
      containerRef={workspaceBodyRef}
      onCloseEnv={() => { setEnvManual(false); setFuldRude((v) => v === 'env' ? '' : v) }}
      onCloseTools={() => {
        setTerminalOpen(false); setFilesOpen(false); setChangesOpen(false)
        setJobsOpen(false); setBrowserOpen(false); setDesktopOpen(false)
        setSideOpgaveOpen(false); setArtifactsOpen(false); setPlansOpen(false); setPrOpen(false)
        setAgentsOpen(false); setUsagesOpen(false)
        setFuldRude('')
      }}
    />
  ) : null

  // ── Tom/ny samtale: header øverst, composer centreret i den faktiske resterende bredde ──
  if (isEmpty) {
    // Ingen synlig kode-session for en ikke-Desk klient (5/12-2026): der er
    // intet at arbejde i, og panelerne er allerede tvunget lukkede via
    // `skinneAaben` og `miljoeVises`. Beskeden siger hvad man goer.
    if (ingenSynligSession) {
      return (
        <div className="codeview empty">
          {/* Ingen header (5/12-2026): den baerer sessionstitlen og ikonerne.
              Der er ingen session, saa der er intet navn at vise — og ingen
              ikoner der kan aabne noget. Beskeden er hele fladen. */}
          <div className="desk-workspace-body" ref={workspaceBodyRef}>
            <div className="desk-conversation-col">
              <div className="chat-empty">
                <h2>Ingen kode-sessioner er delt med denne enhed</h2>
                <p>
                  Åbn Jarvis Desk på din egen computer, og slå <strong>Remote Control</strong> til
                  på den session du vil arbejde videre med her. Den dukker op af sig selv.
                </p>
              </div>
            </div>
          </div>
        </div>
      )
    }
    return (
      <div className={`codeview empty${stackAaben ? ' har-skinne' : ''}`}>
        {header}
        <div className="desk-workspace-body" ref={workspaceBodyRef}>
          <div className={`desk-conversation-col${fuldRude ? ' er-skjult-for-fuld' : ''}`}>
            {trustBanner}
            <div className="chat-empty">
              <GreetingHero
                mode="code"
                config={config}
                userName={userName ?? 'Bruger'}
                onSuggest={(text) => resend(text)}
              >
                {workspaceSelector}
                {composer}
              </GreetingHero>
            </div>
          </div>
          {skinne}
        </div>
      </div>
    )
  }

  // ── Delingen blev trukket tilbage: HELE fladen væk (Bjørn 5/12-2026) ──
  // Transcriptet må ikke blive stående. En klient uden adgang skal ikke kunne
  // læse samtalen videre, og et run der kører skrives alligevel til serveren —
  // det fortsætter uden at denne enhed ser det. Samme flade som «ingen delt
  // session», så de to tilstande ikke ser ud som to forskellige systemer.
  if (ikkeDeltSession) {
    return (
      <div className="codeview empty">
        <div className="desk-workspace-body" ref={workspaceBodyRef}>
          <div className="desk-conversation-col">
            <div className="chat-empty">
              <h2>Ikke længere delt</h2>
              <p>
                Denne session er ikke længere synlig for denne enhed. Slå <strong>Remote Control</strong> til
                igen i Jarvis Desk, så kan du fortsætte her.
              </p>
            </div>
          </div>
        </div>
      </div>
    )
  }

  // ── Aktiv samtale ──
  return (
    <>
    <div className={`codeview${stackAaben ? ' har-skinne' : ''}`}>
      <div className="codeview-main">
        {headerActive}
        <div className="desk-workspace-body" ref={workspaceBodyRef}>
          <div className={`desk-conversation-col${fuldRude ? ' er-skjult-for-fuld' : ''}`}>
        {trustBanner}
        <div className="transcript-wrap">
        <WidgetPrompt.Provider value={widgetPrompt}>
        <FladeStemmerContext.Provider value={fladeStemmerKanal}>
        <MessageRail
          containerRef={transcriptRef}
          anchors={railAnchors}
          sikrRendering={vindue.sikrId}
        />
        <div className={`transcript${scroll.atBottom ? ' is-at-bottom' : ''}`} ref={scroll.containerRef} onScroll={scroll.onScroll}>
          <VisAeldre skjulte={vindue.skjulte} onVis={vindue.visFlere} containerRef={transcriptRef} />
          <CodeMessageRows messages={vindue.synlige} compactions={compactionById} nyeFra={nyeFra}
            savedProps={(m) => ({
              presentation: 'code', role: m.role === 'user' ? 'user' : 'assistant',
              blocks: m.content, density: 'compact', streaming: false,
              varighedSekunder: varighedForBesked.get(m.id) ?? null, createdAt: m.created_at,
              runId: m.run_id, beskedId: m.id, sessionId, canUndo: isOwner, config,
              onResend: m.role === 'user' ? resendStabil : undefined,
              pinned: fastgjorte.pins.includes(m.id), onTogglePin: sessionId ? pinFor(m.id) : undefined,
              vote: m.role === 'assistant' ? (stemmer.votes[m.id] ?? null) : undefined,
              onVote: m.role === 'assistant' && sessionId && m.clientStatus !== 'server_missing_keep_stream'
                ? stemStabil : undefined,
              reaction: chatFlow.state.message_reactions_enabled ? (m.role === 'assistant' ? reaktioner.reactions[m.id] : (reaktioner.assistantReactions[m.id] ?? (m.id.startsWith('u-') ? liveUdenMatch : undefined))) : undefined,
              onReaction: chatFlow.state.message_reactions_enabled && m.role === 'assistant' && sessionId && m.clientStatus !== 'server_missing_keep_stream'
                ? reaktionStabil : undefined,
              onRewind: m.role === 'user' && sessionId && !m.id.startsWith('u-') && stream.status !== 'working'
                ? rewindFor(m.id) : undefined,
            })}
            live={visLevendeTur ? liveCodeRow(stream, config, {
              onAnswerPaced: markerSvarPacet, filterQuestions: true,
            }) : null}
            follow={followErLevende
              ? liveCodeRow(followState, config, { elapsedMs: bgElapsedMs }) : null} />
        <ContextualFollowups key={sessionId} config={config} sessionId={sessionId}
          messageId={sessions.messages.at(-1)?.id} busy={runLever || bgActive || afslutterSvarPacing} enabled={!!chatFlow.state.followups_enabled} onSend={resendStabil} />
          {/* Keep the existing single scroll anchor. */}
          <div className="bund-anker" aria-hidden="true" />
        </div>
        </FladeStemmerContext.Provider>
        </WidgetPrompt.Provider>
        </div>
        <div className="composer-area">
        <GenoptagelsesVarsel />
          <div className="composer-notices">
            {/* KORTET STÅR HER — ikke i samtalen (16/11-2026). Se ChatView:
                spoergsmaalet skal staa fast over composeren, ikke findes ved
                at scrolle op i turen. Raekken er historik uden knapper. */}
            {(stream.pendingApproval || (sessionId && stream.pendingApprovals?.[sessionId])) && (
              <GodkendelsesKort sessionId={sessionId ?? null} />
            )}
            {/* pause_and_ask hører HER, ikke i tråden (9/11-2026) — se ChatView. */}
            <PauseAskKort />
            <InterruptedBanner
              status={stream.status}
              onResume={() => stream.continueFromPartial()}
              onAbort={() => void stream.abort()}
            />
            <HangPrompt
              status={stream.status}
              onResume={() => stream.continueFromPartial()}
              onAbort={() => void stream.abort()}
            />
            {/* Bjørn 4/10-2026: «network error og kryds til at trykke — network
                error kan være meget, den er nødt til at vise en fejl.»

                Her stod den RÅ `stream.error` — et `Error`-objekt hvis tekst
                kommer fra browseren («Failed to fetch») eller fra
                `api.ts:256`s `Netværksfejl: ${e.message}`. Ingen alvorlighed,
                intet fix-hint, intet «Prøv igen» — og krydset var bogstaveligt
                talt en tom funktion med en kommentar.

                Den strukturerede `streamError` har eksisteret hele tiden og
                bruges allerede i ChatView: ærlig dansk besked pr. kategori
                (afbrudt / session udløbet / for mange forespørgsler), et
                fix-hint og `retryable`. Samme no-op-kryds blev rettet i
                ChatView 23/6-2026 og aldrig her — anden gang samme fejl, andet
                sted. */}
            {stream.status === 'error' && (stream.streamError || stream.error) && (
              <ErrorBanner
                message={stream.streamError?.message
                  // Fald tilbage på den rå tekst frem for at skjule den: en
                  // ukendt fejl er stadig en fejl, og en tom banner ville
                  // efterlade ham uden noget at handle på.
                  ?? stream.error?.message ?? 'Der opstod en fejl.'}
                severity={stream.streamError?.severity}
                fixHint={stream.streamError?.fixHint}
                onDismiss={() => stream.clearError()}
                onRetry={stream.streamError?.retryable ? () => {
                  const sidste = [...sessions.messages].reverse()
                    .find((m) => m.role === 'user')
                  const tekst = Array.isArray(sidste?.content)
                    ? sidste!.content.map((b) => (b.type === 'text' ? b.text : '')).join('')
                    : ''
                  stream.clearError()
                  // `resend`, ikke `handleSend`: den er rolle-bevidst og
                  // arver de VALGTE praeferencer (model, udbyder, taenke-mode),
                  // praecis som auto-continue. `handleSend` ville kraeve at
                  // jeg opfandt et saet indstillinger her, og saa ville
                  // «Proev igen» sende noget andet end det der fejlede.
                  if (tekst.trim()) resend(tekst)
                } : undefined}
              />
            )}
          </div>
          <JumpToLatest synlig={!scroll.atBottom} live={stream.status === 'working' || (bgActive && followState.status === 'working')} ulaeste={scroll.unread} onClick={() => melder('til-bund')} />
          <TilbagespolBanner fjernet={tilbage.tilbagespolet?.fjernet ?? null} fejl={tilbage.fejl} onFortryd={() => void tilbage.fortryd()} onLuk={tilbage.glem} />
          <KoeChip
            items={koe.items} busy={runLever} kanSteer={!!steerRunId} error={koe.error} online={online}
            onRediger={koe.rediger} onFjern={koe.fjern} onFlyt={koe.flyt} onSendNu={(id) => { void koe.sendNu(id) }}
          />
          {composer}
        </div>
          </div>
          {skinne}
        </div>
      </div>
    </div>
    {shareOpen && <ShareDialog onLuk={() => setShareOpen(false)} />}
    {nySideOpgave !== null && (
      <SideOpgaveDialog
        config={config}
        startTekst={nySideOpgave}
        onClose={() => setNySideOpgave(null)}
        onOprettet={() => {
          // Vis den nye opgave med det samme: aabn panelet hvis det er lukket,
          // og bed det hente igen uden at vente paa sin poll.
          setSideOpgaveOpen(true)
          setSideOpgaveRefresh((n) => n + 1)
        }}
      />
    )}
    </>
  )
}

/** Foerste godkendelses-blok fra en persisteret raekke.
 *
 *  Serveren gemmer `content_json` som en LISTE af blokke. En tom eller
 *  ukendt form maa ikke kaste under render — en enkelt daarlig raekke ville
 *  ellers tage hele transcriptet med sig. */

