import { ContextualFollowups } from '../components/rich/ContextualFollowups'
import { maaPolle, AKTIVE_RUNS_LOFT_SYNLIG_MS } from '../lib/ro'
import { Fragment, useCallback } from 'react'
import { useRammeReducer } from '../lib/useRammeReducer'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useChatScroll } from '../lib/useChatScroll'
import { onCanvasSend, canvasBesked } from '../lib/canvasBus'
import { PanelRight, FileEdit, AudioWaveform, Bot, Globe, ListTodo, Monitor, Terminal, Folder, LayoutList, Diff, SquareStack } from 'lucide-react'
import { DesktopPanel } from '../components/desktop/DesktopPanel'
import { JobsPanel } from '../components/shell/JobsPanel'
import { SideOpgaveListe } from '../components/shell/SideOpgaveListe'
import { JarvisBrowserPanel } from '../components/browser/JarvisBrowserPanel'
import { ArtifactsPanel } from '../components/panel/ArtifactsPanel'
import { PlansPanel } from '../components/panel/PlansPanel'
import { PrPanel } from '../components/panel/PrPanel'
import { ChangesPanel } from '../components/shell/ChangesPanel'
import { EnvironmentPanel } from '../components/code/EnvironmentPanel'
import { DeskDock, type DockToolPanel } from '../components/panel/DeskDock'
import { TerminalPanel } from '../components/panel/TerminalPanel'
import { FilesPanel } from '../components/panel/FilesPanel'
import { SideOpgaveDialog } from '../components/SideOpgaveDialog'
import { paaAendringsFokus } from '../lib/aendringsFokus'
import { useRefPanelLytting } from '../lib/refAabn'
import { registrerSkaerm } from '../lib/skaermRegister'
import { onPauseLuk, onPauseSvar, withoutPauseAsk } from '../lib/pauseAsk'
import { levendeReaktionForUkendtBesked } from '../lib/liveReaktion'
import { useRedning } from '../hooks/useRedning'
import { streamReducer, initialStreamState, liveChatBlokke } from '../lib/streamReducer'
import { varighedFraTider } from '../lib/turTid'
import { useGenopretEfterBrud } from '../lib/genopretEfterBrud'
import { useSessions } from '../hooks/useSessions'
import { useStream } from '../hooks/useStream'
import { useSettings } from '../hooks/useSettings'
import { opretFladeLogSender, saetFladeLogSender } from '../lib/fladeLog'
import { apiFetch } from '../lib/api'
import { usePanel } from '../hooks/usePanel'
import { usePersistedState } from '../hooks/usePersistedState'
import { MessageRow } from '../components/rich/MessageRow'
import { Composer, type ComposerSendOpts } from '../components/shell/Composer'
import { useVoiceConversation } from '../hooks/useVoiceConversation'
import { VoiceConversation } from '../components/chat/VoiceConversation'
import { usePermission } from '../hooks/usePermission'
import { useOnline } from '../hooks/useOnline'
import { useSendeKoe } from '../hooks/useSendeKoe'
import { KoeChip } from '../components/transcript/KoeChip'
import { TilbagespolBanner } from '../components/transcript/TilbagespolBanner'
import { useTilbagespol } from '../hooks/useTilbagespol'
import { JumpToLatest } from '../components/transcript/JumpToLatest'
import { useNyeBeskeder } from '../hooks/useNyeBeskeder'
import { NyeBeskederLinje } from '../components/transcript/NyeBeskederLinje'
import { onStemmeBud, tagStemmeBud } from '../lib/figurBud'
import { HeaderMere } from '../components/shell/HeaderMere'
import { VisningVaelger } from '../components/shell/VisningVaelger'
import { useFigurVist } from '../lib/figurVist'
import '../styles/transcript-ydelse.css'
import { useRaekkeFn, useSenesteFn } from '../lib/stabileHandlinger'
import { StickyPrompt } from '../components/transcript/StickyPrompt'
import { useVisning, VisningContext } from '../lib/visning'
import { readModelPrefs, readThinkingMode } from '../lib/composerPrefs'
import { getContextInfo, getContextUsage, getActiveRunSessions, followRun, compactNow, warmSession, steerRun, cancelRun, type CompactionStats } from '../lib/api'
import { markInteraction } from '../lib/presenceSignal'
import { PresenceDot } from '../components/shell/PresenceDot'
import { DESK_CHROME } from '../lib/deskChrome'
import { ConnectionPill } from '../components/shell/ConnectionPill'
import { CentralBadge } from '../components/shell/CentralBadge'
import { PeakBadge } from '../components/shell/PeakBadge'
import { AndenEnhedMaerke } from '../components/shell/AndenEnhedMaerke'
import { SystemHealth } from '../components/shell/SystemHealth'
import { InterruptedBanner } from '../components/feedback/InterruptedBanner'
import { GenoptagelsesVarsel } from '../components/feedback/GenoptagelsesVarsel'
import { HangPrompt } from '../components/feedback/HangPrompt'
import { ErrorBanner } from '../components/feedback/ErrorBanner'
import { ErrorCard } from '../components/feedback/ErrorCard'
import { GreetingHero } from '../components/chat/GreetingHero'
import { MessageRail } from '../components/chat/MessageRail'
import { VisAeldre } from '../components/code/VisAeldre'
import { useVindueretHistorik } from '../lib/vindueretHistorik'
import { WidgetPrompt } from '../components/rich/WidgetBlock'
import { useRailAnkre } from '../lib/useRailAnkre'
import { skalGenhente } from '../lib/komprimeringsVagt'
import { useFastgjorte } from '../hooks/useFastgjorte'
import { useBeskedStemmer } from '../hooks/useBeskedStemmer'
import { useFladeStemmer } from '../hooks/useFladeStemmer'
import { FladeStemmerContext } from '../components/rich/NativeRichBlock'
import { useBeskedReaktioner } from '../hooks/useBeskedReaktioner'
import { GodkendelsesKort } from '../components/feedback/GodkendelsesKort'
import { PauseAskKort } from '../components/feedback/PauseAskKort'
import { CompactionNotice } from '../components/transcript/CompactionNotice'
import { useChatFlow } from '../hooks/useChatFlow'
import { deriveChatFlow } from '../lib/chatFlowModel'
import { broId, raekkeNoegler, udenAktivRun, normaliseretTekst } from '../lib/transcriptFilter'
import { udenErstattede } from '../lib/gensendDublet'
import { svarPacingGate } from '../lib/svarPacing'
import { ChatFlowOnboarding } from '../components/rich/ChatFlowOnboarding'
import { ChatFlowSuggestion } from '../components/rich/ChatFlowSuggestion'
import { fletGodkendelser, synligeRaekker } from '../lib/godkendelseIFolden'

/** Chat-beskeder er tunge (ca. 420 DOM-noder pr. besked målt 2/12-2026): færre monteres end i Code Mode. */
const CHAT_VINDUE_BASIS = 40
const CHAT_VINDUE_TRIN = 30


/** Genstarter af follow-strømmen UDEN fremgang før vi giver op (14/11-2026).
 *  `followRun` har sit eget loft på 7 forsøg pr. forbindelse, men hver ny
 *  `followRun` starter det forfra — så uden dette loft kunne et run der aldrig
 *  blev terminalt holde klienten i en uendelig løkke. Fem genstarter à ~30 s er
 *  rigeligt til at ride et netværksudfald af; derefter lader vi pollet afgøre
 *  sagen i stedet for at hamre serveren. */
const MAX_FOLLOW_GENSTART = 5

/** Chat-mode. Ved tom/ny samtale: composer centreret midt på skærmen. Ved
 *  første besked oprettes session (hvis nødvendigt) og layoutet skifter — composer
 *  hopper ned i bunden, transcript fylder. */
export function ChatView({
  sessionId, userName = 'du', onOpenPrivacy,
}: {
  sessionId: string | null
  userName?: string
  onOpenPrivacy?: () => void
}) {
  const sessions = useSessions()
  const stream = useStream()
  const { settings, auth } = useSettings()
  const fladeLogRunId = useRef<string | null>(stream.activeRunId)
  fladeLogRunId.current = stream.activeRunId

  // Klientlog ved renderbeslutningen (25/10-2026, side-155f2dc398).
  // MarkdownRenderer ligger dybt i træet og kender hverken API-base eller
  // token. Her er begge kendt, så senderen sættes ét sted og rendereren
  // kalder en funktion der ikke kender transporten. Fail-open: en log der
  // fejler må aldrig koste en rendering.
  useEffect(() => {
    if (!settings) { saetFladeLogSender(null); return }
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    saetFladeLogSender(opretFladeLogSender(() => fladeLogRunId.current, (snapshot) => {
      void apiFetch(cfg, '/flade-log', { method: 'POST', body: snapshot }).catch(() => {})
    }))
    return () => saetFladeLogSender(null)
  }, [settings])
  const { permission } = usePermission()
  const panel = usePanel()
  const chatFlow = useChatFlow()
  const reconciledForRun = useRef<string | null>(null)
  const [pacedAnswerRunId, setPacedAnswerRunId] = useState<string | null>(null)
  // Brister strømmen, ligger svaret allerede gemt på serveren. Hent det hjem.
  useGenopretEfterBrud(stream.status, sessions.activeId ?? null, sessions.refresh)
  const transcriptRef = useRef<HTMLDivElement>(null)
  const [compactAt, setCompactAt] = useState(0)
  // Autonomt baggrunds-run (fx operator_wakeup) i NETOP denne session — som
  // klienten ikke selv driver. Når det opdages, vis at Jarvis arbejder + hent
  // nye beskeder ind, så han "kalder op" i appen (Bjørn 2026-06-13).
  const [bgActive, setBgActive] = useState(false)
  // Takeover-banner: når den ÅBNE session får cross-device-aktivitet (du tager
  // over fra mobilen) vises en lille notits "følger med live", så du ved
  // transcript'en opdaterer sig her — uden at hoppe ud og ind. Nulstilles når
  // aktiviteten stopper, så næste overtagelse vises igen.
  // Follow-stream: token-stream et autonomt wakeup-runs svar live (i stedet for
  // at "dumpe" det ind når det er færdigt). Egen reducer fodret af /follow-SSE'en.
  const [followState, followDispatch] = useRammeReducer(streamReducer, initialStreamState)
  const followCtrlRef = useRef<{ abort: () => void } | null>(null)
  const [bgRunId, setBgRunId] = useState<string | null>(null)
  const [followRetry, setFollowRetry] = useState(0)
  // Loftet der manglede (14/11-2026). `followRetry` blev hævet på HVER fejl, og
  // hver ny `followRun` starter sit eget `attempt`-loft på nul — så
  // `MAX_GENOPTAG` inde i `followRun` kunne aldrig bide. Et run der aldrig blev
  // terminalt holdt dermed klienten i en uendelig genåbnings-løkke; målt i
  // journalen som attach/detach flere gange i sekundet på et KONSTANT
  // `from_idx`. Tælleren nulstilles af ÆGTE fremgang — en modtaget ramme der
  // ikke er ping — så et langt, sundt run stadig må genoptage mange gange.
  const followForsoegRef = useRef(0)
  const followSidsteRunRef = useRef<string | null>(null)

  // Debounced refresh (Bjørn 2026-06-29): vi havde FIRE stablede sessions.refresh()-
  // timere (700/2200ms efter eget done + 600/2000ms efter et fulgt run sluttede).
  // De ramte mergeServer i hurtig rækkefølge midt i bro/server/follow-vinduet og
  // forstørrede "3 svar lander samtidig"-racen. Nu coalescer alle persist-latency-
  // hentninger til ÉN refresh: hvert kald nulstiller en kort timer, så en byge af
  // triggere bliver præcis én GET. Dækker stadig sen persistering (sidste kald
  // vinder) men krymper race-vinduet markant.
  const debouncedRefreshTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const debouncedRefresh = (delayMs = 800) => {
    if (debouncedRefreshTimer.current) clearTimeout(debouncedRefreshTimer.current)
    debouncedRefreshTimer.current = setTimeout(() => {
      debouncedRefreshTimer.current = null
      void sessions.refresh()
    }, delayMs)
  }
  useEffect(() => () => {
    if (debouncedRefreshTimer.current) clearTimeout(debouncedRefreshTimer.current)
  }, [])

  // Context-ring (#9): hent autocompact-tærsklen én gang.
  useEffect(() => {
    if (!settings) return
    getContextInfo({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken })
      .then((r) => setCompactAt(r.compact_at))
      .catch(() => setCompactAt(0))
  }, [settings])

  // Context-ring: BACKEND-AUTORITATIVT fyld. Den gamle ring fodredes af per-tur stream-usage
  // (usage.input) der nulstilledes mellem ture og hoppede ulogisk (1 besked = 40%, næste =
  // tom — Bjørn 2026-06-23). Nu poller vi det ÆGTE transcript-estimat siden sidste compact —
  // præcis det tal autocompact selv måler mod. Persistent + harmonerer med compaction (vokser
  // mod loftet, falder når den fyrer). Re-poll ved session-skift + når stream-status skifter
  // (tur-grænser) + langsom interval.
  const [contextTokens, setContextTokens] = useState(0)
  const [overheadTokens, setOverheadTokens] = useState(0)
  const [modelWindow, setModelWindow] = useState(0)
  const [lastCompactAt, setLastCompactAt] = useState('')
  const [compacting, setCompacting] = useState(false)
  const [compactions, setCompactions] = useState<CompactionStats[]>([])
  const komprRef = useRef<{ sid: string | null; v: string | null }>({ sid: null, v: null })
  useEffect(() => {
    if (!settings || !sessionId) { setContextTokens(0); setOverheadTokens(0); setModelWindow(0); setLastCompactAt(''); setCompacting(false); setCompactions([]); return }
    let alive = true
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    const poll = () => getContextUsage(cfg, sessionId)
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
      .catch(() => { /* behold sidste kendte ved netværksfejl */ })
    poll()
    const id = setInterval(() => {
      // Komprimering kører videre i fuld fart; ellers sjældnere i ro (ro.ts).
      if (!maaPolle('chat-kontekst', 6000, compacting)) return
      poll()
    }, compacting ? 1200 : 6000)
    return () => { alive = false; clearInterval(id) }
  }, [settings, sessionId, stream.status, compacting])

  // Prewarm-on-return: når vinduet får fokus igen (bruger vender tilbage efter en
  // pause), varm sessionens DeepSeek-prefix så DEN FØRSTE besked rammer cachen i
  // stedet for cold prefill (~32k tokens = de oplevede >10s). Serveren throttler
  // 45s pr. session; best-effort/fire-and-forget. Session-åbning dækkes desuden
  // server-side (GET /chat/sessions/{id}). Se warmSession / session_prewarm.
  useEffect(() => {
    if (!settings || !sessionId) return
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    warmSession(cfg, sessionId)  // varm straks når en session vises
    const onFocus = () => { warmSession(cfg, sessionId) }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [settings, sessionId])

  useEffect(() => { if (sessionId) sessions.select(sessionId) }, [sessionId])

  // Fortæl main-processen hvilken session der er fremme, så en operator_wakeup
  // re-engagerer i NETOP denne desk-samtale (ikke en frisk/Discord).
  useEffect(() => {
    const b = (window as unknown as { jarvisDesk?: { setActiveSession?: (s: string | null) => void } }).jarvisDesk
    b?.setActiveSession?.(sessionId)
  }, [sessionId])

  // Pickup af autonome baggrunds-runs (operator_wakeup mv.): poll backend for
  // om DENNE session har et aktivt run vi ikke selv driver. Mens det kører:
  // vis liveness + hent nye beskeder ind, så Jarvis' selv-startede svar dukker
  // op live i appen i stedet for at kræve et manuelt session-skift.
  useEffect(() => {
    if (!settings || !sessionId) { setBgActive(false); return }
    const cfg = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    let cancelled = false
    // Häng-detektor: antal polls i træk hvor VI tror vi streamer denne session,
    // men serveren IKKE har et aktivt run for den.
    let staleMisses = 0
    // Efterslæb: bliv ved med at hente et par gange EFTER et baggrunds-run
    // slutter, så en sent-persisteret besked også fanges (ikke kun én hentning).
    let cooldown = 0
    // Latch: et autonomt wakeup-run kan være SÅ kort (~3s, én besked) at det
    // starter+slutter mellem to polls → ring/systray/header (drevet af bgActive)
    // ville aldrig nå at reagere. Når et run ses, hold bgActive i ≥6s så
    // indikatorerne reagerer synligt (Bjørn 2026-06-13).
    let bgUntil = 0
    const tick = () => {
      // Ingen kigger → sjældnere (ro.ts). Fuld fart mens vi selv streamer, og
      // så længe der sidst blev set et baggrunds-run.
      // `loftSynligMs`: et SYNLIGT vindue i ro skal stadig opdage en vækning inden for et par
      // sekunder — han sidder og venter på den uden at røre skærmen (12/11-2026).
      if (!maaPolle('chat-aktive-runs', 1500, {
        fuldFart: stream.status === 'working' || Date.now() < bgUntil,
        loftSynligMs: AKTIVE_RUNS_LOFT_SYNLIG_MS,
      })) return
      void getActiveRunSessions(cfg)
        .then((runs) => {
          if (cancelled) return
          const currentRun = runs.find((run) => run.session_id === sessionId)
          const serverHasRun = !!currentRun
          // 'working' = vi driver selv et run → ikke et baggrunds-run.
          // Efter message_stop er det detached run stadig live under efterbehandling.
          // Det er ikke et nyt baggrunds-run og skal ikke starte /follow igen.
          const active = serverHasRun && stream.status !== 'working'
            && (!currentRun?.run_id || currentRun.run_id !== stream.activeRunId)
          setBgRunId(active ? currentRun?.run_id || null : null)
          if (active) bgUntil = Date.now() + 6000
          setBgActive(active || Date.now() < bgUntil)
          if (active) { cooldown = 3; void sessions.refreshMessages() }       // mens det kører
          else if (cooldown > 0) { cooldown -= 1; void sessions.refreshMessages() } // efterslæb
          else if (stream.status !== 'working') {
            // ROBUSTHED (cross-device realtime, Bjørn 2026-06-20): et kort mobil-
            // svar-run kan starte+slutte mellem to ChatView-polls → vi misser
            // active-kanten (sidebar fangede den, men transcript'en opdaterede
            // aldrig). Pluk derfor ALTID den åbne sessions beskeder op når vi
            // ikke selv streamer. Billig GET; mergeServer dedup'er → ingen flicker.
            void sessions.refreshMessages()
          }

          // HÄNG-DETEKTOR — NEUTRALISERET (Bjørn 2026-06-29: "mobil tog over /
          // desk hænger"). Vi aborterede før vores EGEN stadig-levende stream
          // når /active-runs missede sessionen 3 polls i træk (~4.5s). Men det
          // miss er et FALSK negativt under en langsom tool-runde: ping-loopet på
          // det detached event-loop sultes når tool'et arbejder synkront →
          // last_append_at fryser → live_run_ids dropper sessionen kortvarigt,
          // selvom runnet er i bedste velgående (server-autoritativt). Vores abort
          // dræbte så den levende stream → spinner hænger → takeover-banner, mens
          // mobilen (passiv follower) blev ved at vise broadcast'en. Et ÆGTE dødt
          // run dækkes nu udelukkende af stream-klientens 90s ping-watchdog
          // (streamClient PING_TIMEOUT_MS → onHung → synlig prompt). At tabe en
          // ægte abort er ufarligt (watchdog'en fanger den); en FALSK abort var
          // selve fejlen. Server-side er _LIVE_IDLE_S samtidig hævet 20→45s så
          // active-runs-misset bliver sjældnere overhovedet. Vi tæller stadig
          // miss'ene (observerbarhed/fremtidig brug) men handler ikke på dem.
          if (stream.status === 'working' && stream.workingSessionId === sessionId && !serverHasRun) {
            staleMisses += 1
          } else {
            staleMisses = 0
          }
        })
        .catch(() => { /* behold sidste — ingen flicker ved netværks-blip */ })
    }
    tick()
    const id = setInterval(tick, 1500) // hurtigere → fanger korte autonome runs
    return () => { cancelled = true; clearInterval(id) }
  }, [settings, sessionId, stream.status, stream.workingSessionId, stream.activeRunId])

  useLayoutEffect(() => {
    if (stream.status === 'done' && stream.blocks.length > 0 && reconciledForRun.current !== stream.activeRunId) {
      reconciledForRun.current = stream.activeRunId
      sessions.reconcile({
        id: `a-${stream.activeRunId ?? Date.now()}`,
        role: 'assistant',
        // Broen skal bære run-id'et, ellers forsvinder «Vis flade-ID'er» ved overdragelsen (række 11).
        run_id: stream.activeRunId ?? undefined,
        content: stream.blocks,
        created_at: new Date().toISOString(),
        parent_id: null,
      })
      // Hent serverens GEMTE (rensede + normaliserede) besked og lad den overtage
      // placeholderen. Backend-guarden kan have erstattet/sanitizeret en tool-echo-
      // leak, og normalizer'en har struktureret teksten — det er den version der
      // skal stå, ikke vores rå live-stream. Én debounced refresh (var 2 stablede
      // timere) dækker persist-latency uden at forstørre bro/server-racen.
      debouncedRefresh(2000)
    }
    return undefined
  }, [stream.status])

  // Systray-spinner ved autonomt baggrunds-run (StreamContext styrer egne runs).
  // Får trayState='working' så ikonet drejer ligesom ved et normalt run.
  useEffect(() => {
    if (!bgActive) return
    const b = (window as unknown as { jarvisDesk?: { setActiveRun?: (id: string | null) => void } }).jarvisDesk
    b?.setActiveRun?.('autonomous')
    return () => { b?.setActiveRun?.(null) }
  }, [bgActive])

  // Follow-stream GENAKTIVERET (2026-06-19): den server-autoritative /live-
  // endpoint (server_authoritative_runs flag) er præcis translate-i-ENDPOINT-
  // redesignet kommentaren ventede på — frames læses fra run_event_log (translate
  // sker i den detached run-sti, IKKE i follow-endpointet), så den gamle
  // run-livscyklus-bug + abort-støj er væk. bgActive-guarden (stream.status !==
  // 'working') sikrer vi ALDRIG følger vores eget aktive send → ingen dobbelt-
  // render. followRun håndterer 204 (intet aktivt run) + abort rent.
  const FOLLOW_ENABLED = true
  useEffect(() => {
    if (!FOLLOW_ENABLED || !bgActive || !sessionId || !settings) return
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
    if (bgRunId) followDispatch({ type: 'system_event', kind: 'follow_start', payload: { run_id: bgRunId } } as never)
    followCtrlRef.current = followRun(
      cfg, sessionId,
      (ev) => {
        if (!alive) return
        if (ev.type === 'message_stop') stopped = true
        // Ægte fremgang: nulstil genstarts-loftet. Pings tæller ikke — de er
        // keepalive og beviser ikke at runnet rører sig.
        if (ev.type !== 'ping') followForsoegRef.current = 0
        followDispatch(ev)
      },
      (reason) => {
        if (!alive) return
        followCtrlRef.current = null
        // Et fulgt (cross-device/autonomt) run er afsluttet → hent den
        // persisterede + rensede besked ind i den ÅBNE transcript. Uden dette
        // står visningen tom indtil bruger skifter session (sessions.refresh i
        // pollet kan misse det sidste run hvis bgActive lige er droppet). Én
        // debounced refresh (var 2 stablede timere) dækker persist-latency.
        if (reason === 'terminal' || reason === 'reconcile' || reason === 'idle') {
          debouncedRefresh(2000)
        }
        // En tabt passiv SSE må ikke stå stille resten af runnet. Et normalt
        // message_stop afventer næste run-id; et netværksbrud prøver igen —
        // men kun indtil loftet. Uden det blev hver fejl til en ny `followRun`
        // med et nulstillet `attempt`, altså en løkke uden ende.
        if (reason === 'error' && !stopped && bgRunId) {
          if (followForsoegRef.current >= MAX_FOLLOW_GENSTART) {
            // Vi kommer ingen vegne. Stop med at hamre; hent det persisterede
            // indhold, så visningen ikke står tom, og lad pollet afgøre sagen.
            debouncedRefresh(2000)
            return
          }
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

  // Én scroll-koordinator (spec'ens punkt 1a, 29/9-2026). Før skrev fire steder i
  // dette view til `scrollTop`, hver med sin egen opfattelse af hvem der bestemte:
  // scrollToBottom, ny-session/ny-besked-effekten, usePinVedStart, useFastholdBund
  // og ResizeObserveren. Nu melder de alle intent, og koordinatorens `melder`
  // afgør om der må skrives. `arbejder` er dit EGET svar (pin-ved-start); `aktiv`
  // er alt arbejde, også et cross-device run (interval-nettet).
  // 25/10-2026: pacing-flaget skal beregnes FØR scroll-hooken. Paceren skriver
  // svaret ud over flere sekunder EFTER `status` bliver `done`, og i den fase
  // voksede indholdet uden at nettet kørte — det var fejlen Bjørn så i PWA'en.
  const primaryChatModel = useMemo(() => deriveChatFlow({
    blocks: liveChatBlokke(stream),
    workingStep: stream.workingStep,
    rundeEtiketter: stream.rundeEtiketter,
    tankeResumeer: stream.tankeResumeer,
    finalAnswerStarted: stream.finalAnswerStarted,
    status: stream.status,
  }), [stream])
  // Tre spørgsmål, tre svar (29/10-2026). Før var det ÉT flag der både skulle
  // gate paceren OG filteret — faldt det bort (fordi et værktøj efter teksten
  // tømte `finalBlocks`), forsvandt begge i samme frame. Se `lib/svarPacing.ts`.
  const levendeTekst = normaliseretTekst(liveChatBlokke(stream))
  const pacing = svarPacingGate({
    status: stream.status,
    activeRunId: stream.activeRunId,
    pacedAnswerRunId,
    harSlutblok: primaryChatModel.finalBlocks.some(
      (block) => block.type === 'text' && block.text.length > 0,
    ),
    finalAnswerStarted: stream.finalAnswerStarted,
    levendeTekst,
  })
  const afslutterSvarPacing = pacing.afslutterSvarPacing

  const scroll = useChatScroll(transcriptRef, {
    arbejder: stream.status === 'working',
    aktiv: stream.status === 'working' || bgActive || followState.status === 'working',
    pacer: afslutterSvarPacing,
  })
  const { melder } = scroll

  // Stream-blokke der vokser, holdes i bund af browserens scroll-anker
  // (.bund-anker nederst i transcriptet, styles/transcript-ydelse.css) — ikke
  // af en effekt der læste scrollHeight ved hver opdatering (19/9-2026).

  // Ny session eller nyt indhold: HVAD der skete meldes her — om der må flyttes
  // på rullen afgør koordinatoren. Et svar der lander som en erstattet besked
  // (samme antal) eller ved refresh efter et autonomt run fanges ikke her; det
  // er interval-nettet i koordinatoren der dækker det (Bjørn 17/9-2026).
  const lastScrolledSession = useRef<string | null>(null)
  useEffect(() => {
    if (!transcriptRef.current) return
    const isNewSession = lastScrolledSession.current !== sessionId
    if (isNewSession) {
      // Først når der ER beskeder i den nye session husker vi den — ellers skal
      // den første besked der lander stadig følge med ned.
      if (sessions.messages.length > 0) lastScrolledSession.current = sessionId
      melder('ny-session')
      return
    }
    melder('ny-besked')
  }, [sessions.messages.length, sessionId, melder])

  const doSend = async (text: string, opts: ComposerSendOpts) => {
    tilbage.glem() // fortryd lukker ved næste besked (Claude Desktop §8)
    markInteraction()  // device-presence: markér aktiv interaktion på denne enhed
    let sid = sessionId ?? sessions.activeId
    if (!sid) {
      const created = await sessions.create('Ny samtale')
      sid = created.id
    }
    // v2-stream kræver en ikke-tom besked. Ved billede-kun send bruges filnavnene
    // som fallback-tekst (backend afviser ellers med 400). Jarvis ser endnu ikke
    // selve billedet — vision-wiring i start_visible_run er en separat backend-opgave.
    const message = text.trim() || opts.attachments.map((a) => a.name).join(', ') || 'Vedhæftet'
    const imageBlocks = opts.attachments
      .filter((a) => a.isImage && a.src)
      .map((a) => ({ type: 'image' as const, src: a.src as string, alt: a.name }))
    const content = [
      ...(text.trim() ? [{ type: 'text' as const, text }] : []),
      ...imageBlocks,
      ...(!text.trim() && imageBlocks.length === 0 ? [{ type: 'text' as const, text: message }] : []),
    ]
    sessions.appendOptimistic({
      id: `u-${Date.now()}`,
      role: 'user',
      content,
      created_at: new Date().toISOString(),
      parent_id: null,
    })
    // Dit eget svar starter → til bund og bliv der (Claude Desktops pin, §10).
    melder('pin-start')
    stream.send(message, {
      sessionId: sid,
      approvalMode: opts.permission,
      attachmentIds: opts.attachments.map((a) => a.id),
      fileRefs: opts.mentions,
      projectId: opts.projectId,
      model: opts.model,
      providerChoice: opts.providerChoice,
      thinkingMode: opts.thinkingMode,
    })
  }

  // Gensend: send en tidligere bruger-besked igen uden copy-paste. Bruger
  // aktuelle composer-præferencer (model/provider/permission).
  const resend = (text: string, modelOverride?: string) => {
    const prefs = readModelPrefs()
    handleSend(text, {
      planMode: false,
      permission,
      attachments: [],
      model: modelOverride ?? prefs.model,
      providerChoice: prefs.providerChoice,
      // Gensend arver det VALGTE, ikke en hardkodet vaerdi: trykker man «igen»
      // efter at have sat Dyb, skal den taenke dybt igen.
      thinkingMode: readThinkingMode(),
    })
  }

  /** Sidste bruger-besked som ren tekst — det man prøver igen med. */
  const sidsteBrugerTekst = () => {
    const last = [...visibleMessages].reverse().find((m) => m.role === 'user')
    return Array.isArray(last?.content)
      ? last!.content.map((b) => (b.type === 'text' ? b.text : '')).join('')
      : ''
  }

  // Redningshandlinger. Slår kun checkpoints op NÅR der er en fejl.
  const redning = useRedning({
    config: settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined,
    sessionId,
    isOwner: auth?.role === 'owner',
    aktiv: stream.status === 'error',
    model: readModelPrefs().model,
    prøvIgenMed: (m) => {
      const t = sidsteBrugerTekst()
      stream.clearError()
      if (t.trim()) resend(t, m)
    },
  })


  // Ét STABILT config-objekt. Composer, GreetingHero og ~20 andre effekter har
  // `config` som dependency, og et nyt objekt pr. render fik dem alle til at
  // fyre ved HVER render — og under en tur re-rendres ChatView per stream-event.
  // Det var mekanismen bag spammet: hvert tool-kald gav nye kald til
  // /chat/visible-providers og /api/connectors. Målt 11/11-2026: 4.733 kald til
  // visible-providers på 20 min, hvoraf 3.986 blev 429'et af husets egen
  // rate-limiter. Primitive deps → objektet skifter kun når værdierne gør.
  const apiConfig = useMemo(
    () => (settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined),
    [settings?.apiBaseUrl, settings?.authToken],
  )

  const streaming = stream.status === 'working'
  // Runnet lever paa serveren ogsaa mens klientens forbindelse er nede
  // (reconnecting/hung — status er `override ?? reducer`). Kø, steer og stop
  // skal følge RUNNET, ikke forbindelsen (Bjørn 16/11-2026).
  const runLever = streaming || stream.status === 'reconnecting' || stream.status === 'hung'
  const historicalChatMode = chatFlow.state.preference === 'calm' ? 'calm' : 'living'
  const primaryChatMode = stream.activeRunId
    ? chatFlow.activeModeForRun(stream.activeRunId)
    : historicalChatMode
  const followedRunId = followState.activeRunId ?? bgRunId
  const followedChatMode = followedRunId
    ? chatFlow.activeModeForRun(followedRunId)
    : historicalChatMode
  const markerSvarPacet = useCallback(() => {
    if (stream.activeRunId) setPacedAnswerRunId(stream.activeRunId)
  }, [stream.activeRunId])
  const observedChatRuns = useRef(new Set<string>())
  const expandedChatRuns = useRef(new Set<string>())
  // Den levende tur står nu inde i transskriptets .map() sammen med historikken,
  // så dens props skal være stabile — ellers bryder den MessageRow's memo for
  // HELE samtalen ved hver stream-opdatering (samme krav som `stabileHandlinger`
  // stiller til de persisterede rækker).
  const markerArbejdeUdvidet = useCallback(() => {
    if (stream.activeRunId) expandedChatRuns.current.add(stream.activeRunId)
  }, [stream.activeRunId])
  useEffect(() => {
    const runId = stream.activeRunId
    if (!runId || !['done', 'interrupted', 'error'].includes(stream.status)
      || observedChatRuns.current.has(runId)) return
    observedChatRuns.current.add(runId)
    void chatFlow.recordObservation({
      meaningful_steps: primaryChatModel.allSynthesis.length,
      expanded_work: expandedChatRuns.current.has(runId),
    }).catch(() => { /* Preference telemetry never blocks the transcript. */ })
  }, [chatFlow, primaryChatModel.allSynthesis.length, stream.activeRunId, stream.status])

  // Kø: skriver man mens Jarvis streamer ELLER mens man er offline, lægges beskeden
  // i kø og sendes automatisk når turen er færdig / forbindelsen er tilbage (§14.1).
  // Deterministisk — ikke nudge.
  const online = useOnline()
  // Manuel compaction (Claude-Code-stil /compact). Udløser samme motor NU. Valgfri fokus:
  // "/compact behold API-kontrakten vi lige lavede".
  const triggerManualCompact = async (focus: string) => {
    if (!settings || !sessionId) return
    setCompacting(true)  // optimistisk → liveness-linjen + composer-pausen tænder straks
    try {
      await compactNow({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }, sessionId, focus)
    } catch { /* pollen forliger tilstanden */ }
  }

  const koe = useSendeKoe({
    arbejder: runLever, online, send: doSend,
    // «Send nu» midt i et run: serverens steer samler beskeden op ved næste
    // runde-grænse, så den afbryder ikke turen (Bjørn 3/10-2026).
    steer: async (text) => {
      const runId = stream.activeRunId ?? followState.activeRunId ?? bgRunId
      if (!settings || !runId) throw new Error('Venter på run-id. Prøv igen om lidt.')
      await steerRun({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }, runId, text)
    },
    kanSteer: !!(stream.activeRunId ?? followState.activeRunId ?? bgRunId),
  })
  // pause_and_ask holder det aktuelle run åbent og venter på svaret. Det må
  // derfor aldrig ende i den almindelige kø, som først tømmes NÅR run'et er
  // færdigt. Et levende run får svaret via steer; et historisk kort starter
  // fortsat en almindelig brugerbesked.
  const pauseSvarRef = useRef<(svar: string) => void>(() => {})
  pauseSvarRef.current = (svar) => {
    const runId = stream.activeRunId
    if (runId) {
      if (!settings) return
      void steerRun({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }, runId, svar)
      return
    }
    resend(svar)
  }
  useEffect(() => onPauseSvar((svar) => pauseSvarRef.current(svar)), [])
  // Krydset på pause_and_ask: spørgsmålet afvises uden svar. Et levende run
  // skal have besked, ellers venter det for evigt — og composeren låser, fordi
  // dens kø først tømmes når run'et slutter. Uden aktivt run er der intet at
  // fortsætte, så der sendes intet (et historisk kort må ikke starte en tur).
  const pauseLukRef = useRef<() => void>(() => {})
  pauseLukRef.current = () => {
    const runId = stream.activeRunId
    if (!runId || !settings) return
    void steerRun(
      { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken },
      runId,
      'Lukket uden svar — fortsæt som du vurderer bedst.',
    )
  }
  useEffect(() => onPauseLuk(() => pauseLukRef.current()), [])
  // Visningen (normal/Tænkning/Alt) — Claude Desktops tre, pr. samtale på serveren.
  const { visning, skift: skiftVisning } = useVisning(
    settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined, sessionId,
  )  // Spol tilbage + fortryd (Claude Desktop §8). Fortryd lukker ved næste besked.
  const tilbage = useTilbagespol({ config: settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined, sessionId, genindlaes: () => sessions.refresh() })
  useEffect(() => { tilbage.glem() }, [sessionId]) // eslint-disable-line react-hooks/exhaustive-deps


  const handleSend = (text: string, opts: ComposerSendOpts) => {
    const t = text.trim()
    if (/^\/compact(\s|$)/i.test(t)) {
      const focus = t.replace(/^\/compact\s*/i, '').trim()
      void triggerManualCompact(focus)
      return  // kommando, ikke en chat-besked
    }
    koe.sendEllerKoe(text, opts)
  }

  // Canvas-panelet sender sin rettede tekst tilbage som en almindelig besked.
  // Lytteren går via en ref, så handleSend (genskabt hver render) altid er den friske.
  const handleSendRef = useRef(handleSend)
  handleSendRef.current = handleSend
  useEffect(() => onCanvasSend((c) => {
    const prefs = readModelPrefs()
    handleSendRef.current(canvasBesked(c), {
      planMode: false, permission, attachments: [],
      model: prefs.model, providerChoice: prefs.providerChoice, thinkingMode: readThinkingMode(),
    })
  }), [permission])

  // MAALT 11/11-2026: sessioner vokser til 13.165 beskeder (13 mio. tegn), og
  // alle fem afledninger nedenfor koerte paa HELE listen ved hvert tastetryk —
  // fordi komponisten sidder i samme trae som transkriptet. `sessions.messages`
  // er React-state og skifter kun naar beskedlisten faktisk aendres, saa den er
  // en stabil afhaengighed at memoize paa.
  const visibleMessages = useMemo(
    () => sessions.messages.filter((m) => m.role === 'user' || m.role === 'assistant'),
    [sessions.messages],
  )
  // Godkendelsen er ARBEJDE i turen, ikke en samtale-besked (31/10-2026).
// `fletGodkendelser` grupperer pending+afgoerelse til ÉN linje og laegger den
// ind i den assistent-tur den hørte til. En raekke hvis tur endnu ikke er
// skrevet bliver staaende — den skal kunne besvares NU.
  // Samme grund som `visibleMessages`: begge koerte paa hele listen ved hver render.
  // Den HENTEDE ventende godkendelse flettes IKKE længere ind som række
  // (16/11-2026, anden vending). Den var broen til det gamle mønster hvor
  // transcriptet var den besvarbare flade; nu står kortet over composeren, og
  // en syntetisk række ville vise det samme spørgsmål to steder på skærmen.
  const flettede = useMemo(() => fletGodkendelser(sessions.messages), [sessions.messages])
  // Bobler der er ERSTATTET af et gensend. Den gamle kopi bliver liggende i
  // `sessions.messages` (historikken må ikke ændres), men skjules i visningen —
  // ellers stod to ens bobler (Bjørn 12/11-2026).
  const [erstattede, setErstattede] = useState<ReadonlySet<string>>(() => new Set())
  /* 6/12-2026 — `approval_request` er FJERNET fra denne liste.
   *
   * Bjørn: «de hopper udenfor hoved under streamingen og tilbage efter så
   * knækket hovedet fold … alt det du skriver blinker ud og tom skærm».
   *
   * Målt i `chat_messages`: rækkefølgen er `tool → approval → tool →
   * assistant`. Assistent-rækken skrives først ved turens SLUTNING, så mens
   * turen kører findes der INGEN række at flette godkendelsen ind i —
   * `fletGodkendelser` lader den derfor stå som selvstændig besked. Den stod
   * dermed uden for hovedets fold under streamen, og flyttede ind i folden i
   * samme øjeblik turen blev skrevet. Det er hoppet.
   *
   * Rækken er ren historik uden knapper (16/11-2026). Det besvarbare kort står
   * over composeren, og når turen er skrevet ligger godkendelsen i den fold
   * den hører til. En række der ikke KAN placeres skal ikke vises på en
   * tilfældig plads — det er hele pointen.
   */
  const transcriptMessages = useMemo(
    () => synligeRaekker(udenErstattede(flettede, erstattede)),
    [flettede, erstattede],
  )
  // Mens den levende sluttekst ruller færdig, findes samme svar allerede som
  // lokal bro eller persisteret serverbesked. Skjul KUN samme run indtil den
  // levende række melder færdig; ellers står hele svaret ved siden af pacingen
  // og opleves stadig som et dump.
  //
  // 20/10-2026 (Bjørn): «det sker kun når hovedet folder … kun når det folder
  // og resten af streamen». Gaten var `afslutterSvarPacing`, som kræver
  // `status === 'done'` OG tekst i `finalBlocks`. Går turen tilbage til
  // værktøjsarbejde efter svaret, ligger den sidste grænse EFTER teksten,
  // `finalBlocks` er tom, og gaten faldt bort — mens den levende tur stadig
  // stod på skærmen. Så blev begge rækker tegnet. Reglen følger nu det faktum
  // der betyder noget: tegnes runnet levende, må dets persisterede række ikke
  // også tegnes. Se `lib/transcriptFilter.ts` og dens tests.
  const renderedTranscriptMessages = udenAktivRun(
    transcriptMessages, stream.activeRunId, pacing.filterAktiv,
    // Samme faldback som CodeView: raekken kan mangle `run_id` et kort vindue.
    levendeTekst,
  )

  // MAALT 11/11-2026: den stoerste session har 13.165 beskeder (13 mio. tegn), og ALLE blev tegnet som DOM; vinduet (120, en knap) var første svar.
  // MAALT 2/12-2026 i den rigtige app: 120 chat-beskeder er stadig ca. 55.000 DOM-noder (ca. 420 pr. besked, mod ca. 160 i Code Mode), så vinduet er nu det
  // delte `lib/vindueretHistorik.ts` med mindre grundvindue: kun de seneste CHAT_VINDUE_BASIS beskeder monteres, ældre hentes ind ved rulning mod toppen
  // eller klik, rullepositionen holdes, og rail-hop til en ældre besked monterer den først. Alle beskeder ligger stadig i `sessions.messages`.
  // ── DEN LEVENDE TUR STÅR I SAMME ARRAY SOM HISTORIKKEN (11/12/2026) ──
  //
  // Målt 10/12-2026, frame for frame i Chromium: ved overdragelsen forsvandt
  // svaret i én frame — `msg-block` gik 1→2, markøren på svar-container'en var
  // TABT, og indholdet var tomt i 10–17 ms. Noden blev ikke opdateret; den blev
  // fjernet og en anden monteret. Kontrakten er at svaret skal bevare sin
  // DOM-identitet og ikke forsvinde, genmonteres eller genproduceres.
  //
  // Årsagen var PLACERINGEN, ikke filteret: den levende række stod som et
  // selvstændigt barn EFTER historikkens array, mens den persisterede række står
  // inde i det. To slots i Reacts børneliste giver unmount+mount, uanset hvilken
  // nøgle rækkerne har. Derfor fødes den levende tur nu ind i arrayet på den
  // plads den persisterede række senere indtager, og begge bærer nøglen
  // `run-<run_id>` (se `raekkeNoegler`), så reconciler'en genbruger elementet.
  type LevendeRaekke = { id: string; role: 'assistant'; run_id: string; levende: true }
  const levendeRaekke: LevendeRaekke | null = pacing.visLevendeTur && stream.activeRunId
    ? { id: broId(stream.activeRunId), role: 'assistant', run_id: stream.activeRunId, levende: true }
    : null
  const raekkerTilVisning: readonly (typeof renderedTranscriptMessages[number] | LevendeRaekke)[] = levendeRaekke
    ? [...renderedTranscriptMessages, levendeRaekke]
    : renderedTranscriptMessages
  const vindue = useVindueretHistorik(raekkerTilVisning, sessionId ?? null, transcriptRef, { basis: CHAT_VINDUE_BASIS, trin: CHAT_VINDUE_TRIN })
  const visteTranscriptMessages = vindue.synlige
  const raekkeNoegle = raekkeNoegler(visteTranscriptMessages)

  // Persisterede ture bærer ingen varighed i sig — men assistentrækken
  // skrives ved turens SLUTNING og brugertrækken ved dens START, så spændet
  // mellem de to er turen, målt på serveren. Uden dette forsvandt uret i
  // samme øjeblik strømmen stoppede og den persisterede besked tog over
  // (Bjørn 17/10-2026: «ueret skal osse når strømmen er forbi»).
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
  const compactionById = useMemo(() => new Map(compactions.map((c) => [c.marker_id, c])), [compactions])
  // «Nye beskeder»-skillelinjen: første besked man ikke har set (Claude Desktop §10).
  // Id-listen blev bygget forfra ved hver render — 13.000 strenge pr. tastetryk.
  const visibleIds = useMemo(() => visibleMessages.map((m) => m.id), [visibleMessages])
  const nyeFra = useNyeBeskeder(sessionId ?? null, visibleIds, scroll.atBottom)
  // Reaktionen fra `react_to_message` bærer serverens `message-…`-id, men
  // turens brugerboble hedder `u-<ts>` indtil den er persisteret — Desk
  // henter ikke nye beskeder mens dens egen strøm kører. Uden dette opslag
  // landede emojiet først ved tur-slut (Bjørn 10/12-2026).
  const liveUdenMatch = useMemo(
    () => levendeReaktionForUkendtBesked(stream.liveReaktioner, sessions.messages.map((m) => m.id)),
    [stream.liveReaktioner, sessions.messages],
  )

  // ÉN kilde pr. run (Bjørn 2026-06-29, "3 svar"): når et fulgt run's svar
  // ALLEREDE står i transcript'en (serveren har persisteret det, eller bro-kopien
  // er flettet ind) må vi IKKE samtidig rendere followState.blocks som en tredje
  // kopi. Sammenlign followState's normaliserede tekst med den sidste synlige
  // assistant-besked; matcher de, er det samme svar → undertryk follow-renderen.
  const followText = followState.blocks
    .map((b) => (b.type === 'text' ? b.text : b.type === 'thinking' ? '' : '')).join('')
    .replace(/\s+/g, ' ').trim()
  // Baglaens opslag i stedet for `[...].reverse()`: kopien alene var 13.000
  // elementer pr. render, og den foerste assistent-besked bagfra findes uden.
  const lastVisibleAsst = useMemo(() => {
    for (let i = visibleMessages.length - 1; i >= 0; i--) {
      const m = visibleMessages[i]
      if (m && m.role === 'assistant') return m
    }
    return undefined
  }, [visibleMessages])
  const lastVisibleAsstText = lastVisibleAsst
    ? (Array.isArray(lastVisibleAsst.content)
        ? lastVisibleAsst.content.map((b) => (b.type === 'text' ? b.text : '')).join('')
        : String(lastVisibleAsst.content || '')
      ).replace(/\s+/g, ' ').trim()
    : ''
  const followAlreadyInTranscript =
    followText.length > 0 && lastVisibleAsstText.length > 0 &&
    (lastVisibleAsstText === followText || lastVisibleAsstText.startsWith(followText) || followText.startsWith(lastVisibleAsstText))
  // Saved rail: kapitler + komprimeringer, ikke én streg pr. besked — se lib/railAnkre.ts.
  // Fastgjorte beskeder staar paa skinnen ved siden af kapitlerne — det er
  // det pin-knappen er koblet til (Bjoern 18/9-2026).
  const fastgjorte = useFastgjorte(sessionId)
  const railAnchors = useRailAnkre(
    settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : null,
    sessionId, sessions.messages, stream.status === 'idle', fastgjorte.pins,
  )
  const isEmpty =
    !sessionId ||
    (visibleMessages.length === 0 && stream.status === 'idle' && stream.blocks.length === 0 && koe.items.length === 0 && !bgActive)

  const ensureSessionId = async () => {
    if (sessionId ?? sessions.activeId) return (sessionId ?? sessions.activeId)!
    const created = await sessions.create('Ny samtale')
    return created.id
  }

  // Samtale-mode (Trin 2): hook + overlay. sendMessage = resend (sender med composer-prefs).
  const voiceConfig = settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined
  const voice = useVoiceConversation(voiceConfig, {
    status: stream.status,
    blocks: stream.blocks,
    sendMessage: resend,
  })

  // Jarvis-figurens stemme-ikon (lib/figurBud): buddet kan være kommet før
  // denne flade blev monteret, så det tages både nu og når det bestilles.
  const voiceEnter = voice.enter
  useEffect(() => {
    if (tagStemmeBud()) voiceEnter()
    return onStemmeBud(() => { if (tagStemmeBud()) voiceEnter() })
  }, [voiceEnter])

  // Sideopgave-kortet er FLYTTET UD af chat-mode (Bjørn 8/10-2026): «side-opgaver
  // bør kun vises i code mode i desk.. ikk i chat mode». Kortet hører til hvor
  // der er et arbejdsområde at løse opgaven i — chatten er samtalen, ikke
  // værkstedet. Handlerne og kortet bor nu udelukkende i CodeView.

  const [figurVist, saetFigur] = useFigurVist()

  // Stabile props til rækkerne — ellers holder MessageRow's memo aldrig,
  // og hele samtalen renderes om ved hver stream-opdatering (lib/stabileHandlinger).
  const resendStabil = useSenesteFn(resend)
  /** En widget bad om at sige noget i samtalen.
   *
   *  Teksten er FAERDIG-MAERKET af serveren (`[fra widget «…»] …`) og sendes
   *  som den er. Vi laegger ikke vores eget maerke paa: formatet har ÉN kilde,
   *  saa desk og mobil ikke kan drive fra hinanden.
   *
   *  Staaende regel (Bjoern 3/10-2026): alt der ikke er skrevet fra composeren
   *  skal vaere maerket. Maerket staar derfor i selve beskeden — ikke kun i et
   *  felt klienten kunne glemme at vise — saa BAADE Bjoern og Jarvis kan se at
   *  det var en widget der skrev. `WidgetBlock` sender slet ikke en besked
   *  uden maerke.
   *
   *  Samme vej som side-opgaver og forslag bruger, saa model-, provider- og
   *  taenke-valg arver det VALGTE. */
  const widgetPrompt = useCallback((markeretTekst: string) => {
    const t = markeretTekst.trim()
    // (14/11-2026) Fladen får et UDFALD, ikke bare tavshed. `delivered` lover
    // kun at turen blev startet — den kører i sin egen stream, så dens fejl
    // opstår længe efter dette svar. At kalde det `ok` ville være samme løgn
    // som `send_alert` der kvitterede True mens intet nåede telefonen.
    if (!t) return { status: 'failed' as const, kode: 'empty_action' as const, besked: '', retryable: false }
    try {
      resendStabil(t)
    } catch (e) {
      return {
        status: 'failed' as const,
        kode: 'tool_failed' as const,
        besked: String((e as Error)?.message || e),
        retryable: true,
      }
    }
    return { status: 'delivered' as const, retryable: false as const }
  }, [resendStabil])
  const pinFor = useRaekkeFn((id) => fastgjorte.skift(id))
  const rewindFor = useRaekkeFn((id) => void tilbage.spol(id))
  // Gensend fra en boble: den nye besked erstatter den gamle i VISNINGEN, ellers
  // står der to ens bobler (lib/gensendDublet). Historikken røres ikke.
  const gensendFor = useRaekkeFn((id) => {
    const orig = sessions.messages.find((x) => x.id === id)
    const tekst = Array.isArray(orig?.content)
      ? orig!.content.map((b) => (b.type === 'text' ? b.text : '')).join('')
      : ''
    if (!tekst.trim()) return
    setErstattede((s) => new Set(s).add(id))
    resendStabil(tekst)
  })
  const raekkeConfig = useMemo(
    () => (settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined),
    [settings?.apiBaseUrl, settings?.authToken], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const stemmer = useBeskedStemmer(raekkeConfig, sessionId)
  const stemStabil = useSenesteFn(stemmer.stem)
  const fladeStemmer = useFladeStemmer(raekkeConfig, sessionId)
  const fladeStemmerKanal = useMemo(
    () => ({ votes: fladeStemmer.votes, stem: fladeStemmer.stem }),
    [fladeStemmer.votes, fladeStemmer.stem],
  )
  const reaktioner = useBeskedReaktioner(raekkeConfig, sessionId, runLever, stream.liveReaktioner)
  const reaktionStabil = useSenesteFn(reaktioner.setReaction)

  const composer = (
    <>
      <Composer
        /* `streaming` er kun MIT EGET svar. Et væknings-/baggrunds-run kører ad
           `followState`/`bgActive` og satte derfor aldrig stop-knappen — Bjørn
           12/11-2026: «jeg har aldrig mulighed for at afbryde en wakeup stream».
           Stop skal vises for ALT arbejde i samtalen, ikke kun det jeg selv
           startede her. */
        streaming={runLever || bgActive || followState.status === 'working'}
        onSend={handleSend}
        onVoice={voice.enter}
        voiceSupported={voice.supported}
        onStop={() => {
          // Et follow-run har ingen lokal SSE at abortere — det kører på
          // serveren. Derfor rammes det med `cancelRun(runId)`; kun mit eget
          // svar har en lokal stream der kan afbrydes.
          const runId = followState.activeRunId ?? bgRunId
          if (!streaming && runId && apiConfig) {
            void cancelRun(apiConfig, runId)
            return
          }
          // Under reconnect aborter stream.abort() kun den lokale (døde) SSE —
          // serverens run skal stoppes eksplicit.
          if (runLever && !streaming && stream.activeRunId && apiConfig) void cancelRun(apiConfig, stream.activeRunId)
          void stream.abort()
        }}
        model="deepseek-flash"
        config={apiConfig}
        getSessionId={ensureSessionId}
        sessionId={sessionId}
        showPermissions={auth?.role === 'owner'}
        contextTokens={contextTokens}
        overheadTokens={overheadTokens}
        compactAt={compactAt}
        compacting={compacting}
        onManualCompact={() => void triggerManualCompact('')}
        visKontekstRing={false}
        isOwner={auth?.role === 'owner'}
        onOpenPrivacy={onOpenPrivacy}
        visProjekter
        indsaet={tilbage.indsaet}
        draftKey="chat"
      />
      <VoiceConversation
        active={voice.active}
        state={voice.state}
        mode={voice.mode}
        supported={voice.supported}
        lastProvider={voice.lastProvider}
        setMode={voice.setMode}
        startListening={voice.startListening}
        stopListening={voice.stopListening}
        exit={voice.exit}
      />
    </>
  )

  // Baggrundsjob i CHATTEN ogsaa. Panelet fandtes kun i Code-visningen, saa
  // i chat — hvor Bjoern arbejder mest — var der ingen vej til det overhovedet.
  // (16/9-2026: «hvorfor de ikk bliver vist overhovede … alt du naesten laver
  // bliver vist der i».)
  // Panel-tilstand huskes i localStorage (Bjørn 4/10-2026: «appen husker ikk om
  // de var åbne … alle paneler nulstiller ved app genstart»).
  const [jobsOpen, setJobsOpen] = usePersistedState('jarvis-desk:panel:jobs', false)
  // Miljøet er sit EGET panel (Bjørn 4/12-2026). Foer var dets synlighed
  // betinget af at et af de andre paneler var aabent — saa det kunne ikke
  // aabnes selvstaendigt, og det er praecis den afhaengighed der goer det
  // til en container i stedet for en oversigt.
  const [envOpen, setEnvOpen] = usePersistedState('jarvis-desk:panel:env', false)
  const [terminalOpen, setTerminalOpen] = usePersistedState('jarvis-desk:panel:terminal', false)
  const [filesOpen, setFilesOpen] = usePersistedState('jarvis-desk:panel:files', false)
  const [browserOpen, setBrowserOpen] = usePersistedState('jarvis-desk:panel:browser', false)
  const [desktopOpen, setDesktopOpen] = usePersistedState('jarvis-desk:panel:desktop', false)
  // 3/10-2026: artifact, plan og pr — de tre sidste paneler. De blev afvist
  // statisk i `IKKE_I_DESK`, men komponenterne fandtes hele tiden.
  const [artifactsOpen, setArtifactsOpen] = usePersistedState('jarvis-desk:panel:artifacts', false)
  const [plansOpen, setPlansOpen] = usePersistedState('jarvis-desk:panel:plans', false)
  const [prOpen, setPrOpen] = usePersistedState('jarvis-desk:panel:pr', false)
  // Sideopgaver (8/10-2026). Bjørn: «jeg har intet sted jeg kan se dem».
  // Panelet FANDTES, men lå som en sektion inde i Indstillinger → Arbejdsområde
  // — og det er ikke der man leder efter sine egne opgaver. Nu en rude i samme
  // stak som baggrundsjob, åbnet fra headerens 3-prik-menu.
  const [sideOpgaveOpen, setSideOpgaveOpen] = usePersistedState('jarvis-desk:panel:sideopgaver', false)
  // Opret-dialogen. CodeView har haft den siden 15/10; chat-fladen fik først
  // miljøfeltet 4/12, og uden denne var «Opret side-opgave» den ene knap der
  // ikke kunne trykkes paa i chat. `null` = lukket, `''` = aaben uden forvalgt tekst.
  const [nySideOpgave, setNySideOpgave] = useState<string | null>(null)
  const [, setKoerendeJobs] = useState(0)
  // Aendringer: diff'en mens turen koerer. Samme skinne som jobs — de to kan
  // staa hver for sig i fuld hoejde eller ovenpaa hinanden.
  const [changesOpen, setChangesOpen] = usePersistedState('jarvis-desk:panel:changes', false)
  const [, setAendredeFiler] = useState(0)
  const [fokusFil, setFokusFil] = useState('')
  const [fuldRude, setFuldRude] = useState<'' | 'env' | 'terminal' | 'files' | 'changes' | 'jobs' | 'browser' | 'desktop' | 'sideopgaver'>('')
  const workspaceBodyRef = useRef<HTMLDivElement>(null)

  // Klik paa en fil i «Redigerede N filer» aabner ruden PAA den fil.
  useEffect(() => paaAendringsFokus((sti) => {
    setFokusFil(sti)
    setChangesOpen(true)
  }), [])

  // 27/10-2026: samme lytter som CodeView — en klikket reference i markdown
  // (`side-…`, `asg-…`, `run-…`) aabner det panel der viser den. Én hook, to
  // visninger, saa adfaerden ikke kan divergere mellem chat og code.
  const aabnSideOpgavePanel = useCallback(() => setSideOpgaveOpen(true), [setSideOpgaveOpen])
  const aabnJobsPanel = useCallback(() => setJobsOpen(true), [setJobsOpen])
  useRefPanelLytting({ sideopgave: aabnSideOpgavePanel, jobs: aabnJobsPanel })

  // Jarvis' desk-værktøjer (Claude Desktops ccd_view, 19/9-2026): hvad står på
  // skærmen for denne samtale, og hvordan åbnes/lukkes panelerne. Tilstanden
  // læses gennem en ref, så opslaget ser NU — ikke hvad der gjaldt ved
  // registreringen.
  const skaermNu = useRef({ changesOpen, jobsOpen, preview: panel.open, browserOpen, artifactsOpen, plansOpen, prOpen })
  skaermNu.current = { changesOpen, jobsOpen, preview: panel.open, browserOpen, artifactsOpen, plansOpen, prOpen }
  useEffect(() => {
    if (!sessionId) return
    return registrerSkaerm({
      sessionId,
      flade: 'chat',
      aabne: () => {
        const t = skaermNu.current
        return [t.changesOpen && 'diff', t.jobsOpen && 'tasks', t.preview && 'preview', t.browserOpen && 'browser', t.artifactsOpen && 'artifact', t.plansOpen && 'plan', t.prOpen && 'pr'].filter(Boolean) as string[]
      },
      vis: (p, a) => {
        if (p === 'diff') { setChangesOpen(true); if (a.path) setFokusFil(a.path); return null }
        if (p === 'tasks') { setJobsOpen(true); return null }
        if (p === 'file') {
          if (!a.path) return '`path` er påkrævet for fil-panelet.'
          panel.open_({ kind: 'file', title: a.path.split('/').pop() || a.path, filePath: a.path })
          return null
        }
        if (p === 'browser') { setBrowserOpen(true); return null }
        if (p === 'terminal') return 'Terminalen findes kun i kode-tilstand.'
        if (p === 'artifact') { setArtifactsOpen(true); return null }
        if (p === 'plan') { setPlansOpen(true); return null }
        if (p === 'pr') { setPrOpen(true); return null }
        return `Ukendt panel: ${p}`
      },
      // Lukker Jarvis en rude gennem kanalen, skal dens FULDE visning også
      // slippe. Uden det blev `fuldRude` stående på en rude der var væk, og
      // de to andre var stadig gemt bag den — skinnen stod tom. Fejlen
      // opstod i fletningen 21/9: view-request-kanalen og den fulde visning
      // blev bygget hver for sig og var begge rigtige alene.
      luk: (p) => {
        const rude = p === 'diff' ? 'changes' : p === 'tasks' ? 'jobs' : p === 'browser' ? 'browser' : ''
        if (rude) setFuldRude((v) => (v === rude ? '' : v))
        if (p === 'diff') setChangesOpen(false)
        else if (p === 'tasks') setJobsOpen(false)
        else if (p === 'file') panel.close()
        else if (p === 'browser') setBrowserOpen(false)
        else if (p === 'artifact') setArtifactsOpen(false)
        else if (p === 'plan') setPlansOpen(false)
        else if (p === 'pr') setPrOpen(false)
        return null
      },
    })
  }, [sessionId]) // eslint-disable-line react-hooks/exhaustive-deps

  const activeSession = sessions.sessions.find((s) => s.id === sessionId)
  const chatTitle = activeSession?.title || (isEmpty ? 'Ny samtale' : 'Samtale')
  const skinneAaben = !!settings && (envOpen || terminalOpen || filesOpen || jobsOpen || changesOpen || browserOpen || desktopOpen || artifactsOpen || plansOpen || prOpen || sideOpgaveOpen)
  const cfgSkinne = useMemo(
    () => (settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined),
    [settings?.apiBaseUrl, settings?.authToken], // eslint-disable-line react-hooks/exhaustive-deps
  )

  const envNode = cfgSkinne && envOpen ? (
    <EnvironmentPanel
      config={cfgSkinne}
      kind="container"
      root="repo"
      working={stream.status === 'working'}
      sessionId={sessionId}
      hasHistory={visibleMessages.length > 0}
      refreshKey={stream.status === 'working' ? 0 : 1}
      kontekstTokens={contextTokens}
      overheadTokens={overheadTokens}
      komprimerVed={compactAt}
      modelWindow={modelWindow}
      compacting={compacting}
      lastCompactAt={lastCompactAt}
      onManualCompact={() => void triggerManualCompact('')}
      onOpenAgent={(agent) => panel.openTarget({ type: 'agent', agent, canMessage: true })}
      onOpenBackground={() => setJobsOpen(true)}
      onOpretSideOpgave={() => setNySideOpgave('')}
      fuld={fuldRude === 'env'}
      onFuld={(f) => setFuldRude(f ? 'env' : '')}
      onClose={() => { setEnvOpen(false); setFuldRude((v) => v === 'env' ? '' : v) }}
    />
  ) : null

  const toolPanels: DockToolPanel[] = []
  if (terminalOpen && cfgSkinne) {
    toolPanels.push({
      id: 'terminal',
      node: (
        <TerminalPanel
          config={cfgSkinne}
          kind="container"
          root="repo"
          fuld={fuldRude === 'terminal'}
          onFuld={(f) => setFuldRude(f ? 'terminal' : '')}
          onClose={() => { setTerminalOpen(false); setFuldRude((v) => v === 'terminal' ? '' : v) }}
        />
      ),
    })
  }
  if (filesOpen && cfgSkinne) {
    toolPanels.push({
      id: 'files',
      node: (
        <FilesPanel
          config={cfgSkinne}
          kind="container"
          root="repo"
          fuld={fuldRude === 'files'}
          onFuld={(f) => setFuldRude(f ? 'files' : '')}
          onOpenTerminal={() => setTerminalOpen(true)}
          onClose={() => { setFilesOpen(false); setFuldRude((v) => v === 'files' ? '' : v) }}
        />
      ),
    })
  }
  if (changesOpen && cfgSkinne) {
    toolPanels.push({
      id: 'changes',
      node: (
        <ChangesPanel
          config={cfgSkinne}
          refreshKey={stream.status === 'working' ? 0 : 1}
          onCount={setAendredeFiler}
          fokusFil={fokusFil}
          fuld={fuldRude === 'changes'}
          onFuld={(f) => setFuldRude(f ? 'changes' : '')}
          onOpenFile={(path) => panel.open_({ kind: 'file', title: path.split('/').pop() || path, filePath: path })}
          onClose={() => { setChangesOpen(false); setFuldRude((v) => v === 'changes' ? '' : v) }}
        />
      ),
    })
  }
  if (browserOpen) {
    toolPanels.push({
      id: 'browser',
      node: (
        <JarvisBrowserPanel
          config={cfgSkinne}
          aaben={browserOpen && (!fuldRude || fuldRude === 'browser')}
          fuld={fuldRude === 'browser'}
          onFuld={(f) => setFuldRude(f ? 'browser' : '')}
          onClose={() => { setBrowserOpen(false); setFuldRude((v) => v === 'browser' ? '' : v) }}
        />
      ),
    })
  }
  if (jobsOpen && cfgSkinne) {
    toolPanels.push({
      id: 'jobs',
      node: (
        <JobsPanel
          config={cfgSkinne}
          isOwner={auth?.role === 'owner'}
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
  if (desktopOpen) {
    toolPanels.push({
      id: 'desktop',
      node: (
        <DesktopPanel
          config={cfgSkinne}
          aaben={desktopOpen && (!fuldRude || fuldRude === 'desktop')}
          fuld={fuldRude === 'desktop'}
          onFuld={(f) => setFuldRude(f ? 'desktop' : '')}
          onClose={() => { setDesktopOpen(false); setFuldRude((v) => v === 'desktop' ? '' : v) }}
        />
      ),
    })
  }
  if (sideOpgaveOpen && cfgSkinne) {
    toolPanels.push({
      id: 'sideopgaver',
      node: (
        <SideOpgaveListe
          config={cfgSkinne}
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
  if (plansOpen && cfgSkinne) {
    toolPanels.push({
      id: 'plans',
      node: <PlansPanel config={cfgSkinne} onClose={() => setPlansOpen(false)} />,
    })
  }
  if (prOpen && cfgSkinne) {
    toolPanels.push({
      id: 'pr',
      node: <PrPanel config={cfgSkinne} onClose={() => setPrOpen(false)} />,
    })
  }

  const jobsRude = skinneAaben ? (
    <DeskDock
      envPanel={envNode}
      toolPanels={toolPanels}
      fuldRude={fuldRude}
      containerRef={workspaceBodyRef}
    />
  ) : null

  // Beregnes FØR `header`, som læser den. Lå den nedenfor, ville `header`s
  // initialisering ramme den i dens temporale dødzone — en ReferenceError der
  // først viser sig når headeren faktisk tegnes.
  const showTakeover = bgActive && stream.status !== 'working'

  const header = (
    <div className="chatview-head">
      <div className="chatview-head-left">
        <PresenceDot status={bgActive && stream.status !== 'working' ? 'working' : stream.status} /> <span className="chat-title">{chatTitle}</span>
      </div>
      <div className="chatview-head-right">
        {DESK_CHROME.headerHealth && <SystemHealth errors={stream.canonicalErrors} />}
        {/* «Aktiv på en anden enhed» bor HER nu, ikke som et banner over
            samtalen — ved siden af de andre tilstands-signaler. */}
        <AndenEnhedMaerke aktiv={showTakeover} />
        {DESK_CHROME.centralBadge && settings && (
          <CentralBadge config={{ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }} isOwner={auth?.role === 'owner'} />
        )}
        {DESK_CHROME.peakBadge && settings && (
          <PeakBadge config={{ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }} />
        )}
        {/* Ændringer og Baggrundsjob er ARBEJDSREDSKABER og hører i code mode
            (Bjørn 17/10-2026: «i header i chat mode bør ændrings panel og
            baggrunds panel ikke vises»). Panelerne selv bliver stående i
            tilstanden — det er kun indgangene her der forsvinder, så et åbent
            panel ikke efterlader en knap der ikke kan lukke det. */}
        {DESK_CHROME.headerConnection && settings && (
          <ConnectionPill config={{ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }} />
        )}
        <StickyPrompt containerRef={transcriptRef} beskeder={visibleMessages} />
        <button
          type="button"
          className={`panel-toggle ${browserOpen ? 'active' : ''}`}
          aria-label="Vis/skjul Jarvis' browser" title="Jarvis' browser"
          onClick={() => setBrowserOpen((o) => !o)}
        >
          <Globe size={15} />
        </button>
        {/* Resten i «flere»-menuen (Bjørn 19/9-2026: for mange ikoner).
            4/12-2026: Desktop flyttet herind — samme regel som i code mode:
            kun de paneler man bruger konstant står i rækken. */}
        <HeaderMere
          flade="chat"
          valg={[
            ...(voice.supported ? [{ id: 'stemme', navn: 'Samtale med Jarvis (stemme)', ikon: <AudioWaveform size={14} />, onClick: voice.enter }] : []),
            ...(figurVist !== null ? [{ id: 'figur', navn: 'Jarvis-figuren på skrivebordet', ikon: <Bot size={14} />, aktiv: figurVist, onClick: () => saetFigur(!figurVist) }] : []),
            { id: 'miljoe', navn: 'Miljø', ikon: <LayoutList size={14} />, aktiv: envOpen, onClick: () => setEnvOpen((o) => !o) },
            { id: 'terminal', navn: 'Terminal', ikon: <Terminal size={14} />, aktiv: terminalOpen, onClick: () => setTerminalOpen((o) => !o) },
            { id: 'aendringer', navn: 'Ændringer', ikon: <Diff size={14} />, aktiv: changesOpen, onClick: () => setChangesOpen((o) => !o) },
            { id: 'filer', navn: 'Filer', ikon: <Folder size={14} />, aktiv: filesOpen, onClick: () => setFilesOpen((o) => !o) },
            { id: 'baggrund', navn: 'Baggrundsjob', ikon: <SquareStack size={14} />, aktiv: jobsOpen, onClick: () => setJobsOpen((o) => !o) },
            { id: 'desktop', navn: "Jarvis' desktop", ikon: <Monitor size={14} />, aktiv: desktopOpen, onClick: () => setDesktopOpen((o) => !o) },
            { id: 'sideopgaver', navn: 'Tasks', ikon: <ListTodo size={14} />, aktiv: sideOpgaveOpen, onClick: () => setSideOpgaveOpen((o) => !o) },
            { id: 'canvas', navn: 'Canvas (redigérbart dokument)', ikon: <FileEdit size={14} />, onClick: () => panel.openTarget({ type: 'canvas', canvas: { titel: 'Canvas', tekst: '' } }) },
            { id: 'panel', navn: 'Panel', ikon: <PanelRight size={14} />, aktiv: panel.open, onClick: panel.toggle },
          ]}
        />
      </div>
    </div>
  )

  // ── Tom/ny samtale: header øverst, composer centreret i den faktiske resterende bredde ──
  if (isEmpty) {
    return (
      <div className={`chatview empty${skinneAaben ? ' har-skinne' : ''}`}>
        {header}
        <div className="desk-workspace-body" ref={workspaceBodyRef}>
          <div className={`desk-conversation-col${fuldRude ? ' er-skjult-for-fuld' : ''}`}>
            <div className="chat-empty">
              <GreetingHero
                mode="chat"
                config={settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined}
                userName={userName}
                onSuggest={(text) => resend(text)}
              >
                {composer}
              </GreetingHero>
            </div>
          </div>
          {jobsRude}
        </div>
      </div>
    )
  }

  // ── Aktiv samtale ──
  return (
    <VisningContext.Provider value={visning}>
    <div className={`chatview${skinneAaben ? ' har-skinne' : ''}`}>
      {header}
      <div className="desk-workspace-body" ref={workspaceBodyRef}>
        <div className={`desk-conversation-col${fuldRude ? ' er-skjult-for-fuld' : ''}`}>
      <div className="transcript-wrap">
      <div className="transcript-vaerktoej">
        <VisningVaelger visning={visning} onVisning={(v) => void skiftVisning(v)} />
      </div>
      <WidgetPrompt.Provider value={widgetPrompt}>
      <FladeStemmerContext.Provider value={fladeStemmerKanal}>
      <MessageRail
        containerRef={transcriptRef}
        anchors={railAnchors}
        sikrRendering={vindue.sikrId}
      />
      {/* is-at-bottom slukker bund-fade'en naar man ER i bunden (Bjørn 17/9):
          der er intet nedenfor at tone ud, og masken aad ellers den sidste
          linje. Toppen beholder sin — der ER altid mere ovenfor. */}
      <div className={`transcript${scroll.atBottom ? ' is-at-bottom' : ''}`} ref={scroll.containerRef} onScroll={scroll.onScroll}>
        {/* En fejlet hentning saa foer ud som en TOM samtale — det mest
            foruroligende en chat kan vise (Codex' punkt 2, 21/9-2026). */}
        {sessions.loadFejl && (
          <div className="transcript-loadfejl" role="alert">
            <span>{sessions.loadFejl}</span>
            <button type="button" onClick={sessions.genindlaes}>Prøv igen</button>
          </div>
        )}
        <VisAeldre skjulte={vindue.skjulte} onVis={vindue.visFlere} containerRef={transcriptRef} />
        {visteTranscriptMessages.map((m, i) => 'levende' in m ? (
          /* Den levende tur sidder nu på den plads den persisterede række
             indtager bagefter — samme nøgle og samme `.msg-block`-wrapper. Det
             er dét der gør overdragelsen til en prop-opdatering i stedet for en
             unmount+mount (målt 10/12-2026: noden blev erstattet, og svaret var
             tomt i én frame). */
          <Fragment key={raekkeNoegle[i]}>
            <div data-rail-id={m.id} className="msg-block">
              <MessageRow presentation="chat" chatMode={primaryChatMode} status={stream.status}
                workingStep={stream.workingStep} runId={stream.activeRunId} turStart={stream.turStart} turId={stream.turId} turSlut={stream.turSlut}
                onWorkExpanded={markerArbejdeUdvidet}
                role="assistant" blocks={withoutPauseAsk(liveChatBlokke(stream))} density="compact" streaming={streaming}
                finalAnswerStarted={stream.finalAnswerStarted || stream.svarLaast} arbejdeEfterSvar={stream.arbejdeEfterSvar} rundeEtiketter={stream.rundeEtiketter}
                tankeResumeer={stream.tankeResumeer} config={raekkeConfig} sessionId={sessionId}
                tokens={stream.usage.output}
                paceFinalAnswer={afslutterSvarPacing}
                onAnswerPaced={markerSvarPacet} />
            </div>
          </Fragment>
        ) : m.role === 'compact_marker' ? (
          <div key={raekkeNoegle[i]} data-rail-id={m.id} className="msg-block">
            <CompactionNotice stats={compactionById.get(m.id)} />
          </div>
        ) : (
          <Fragment key={raekkeNoegle[i]}>
          {/* Samme boks som en besked. Stod den som en bar flex-soeskende af
              `.msg-block`, fik den transkriptets fulde bredde, mens beskederne
              har deres egen — saa stregen laa forskudt (Bjoern 23/9-2026). */}
          {m.id === nyeFra && <div className="msg-block"><NyeBeskederLinje /></div>}
          <div data-rail-id={m.id} className="msg-block"
            data-just-completed={m.clientStatus === 'server_missing_keep_stream' ? '' : undefined}>
          <MessageRow
            presentation="chat"
            chatMode={historicalChatMode}
            status="done"
            role={m.role === 'user' ? 'user' : 'assistant'}
            blocks={m.content}
            density="compact"
            streaming={false}
            varighedSekunder={varighedForBesked.get(m.id) ?? null}
            createdAt={m.created_at}
            runId={m.run_id}
            beskedId={m.id}
            sessionId={sessionId}
            canUndo={auth?.role === 'owner'}
            onResend={m.role === 'user' ? gensendFor(m.id) : undefined}
            config={raekkeConfig}
            pinned={fastgjorte.pins.includes(m.id)}
            onTogglePin={sessionId ? pinFor(m.id) : undefined}
            vote={m.role === 'assistant' ? (stemmer.votes[m.id] ?? null) : undefined}
            onVote={m.role === 'assistant' && sessionId && m.clientStatus !== 'server_missing_keep_stream' ? stemStabil : undefined}
            reaction={chatFlow.state.message_reactions_enabled ? (m.role === 'assistant' ? reaktioner.reactions[m.id] : (reaktioner.assistantReactions[m.id] ?? (m.id.startsWith('u-') ? liveUdenMatch : undefined))) : undefined}
            onReaction={chatFlow.state.message_reactions_enabled && m.role === 'assistant' && sessionId && m.clientStatus !== 'server_missing_keep_stream' ? reaktionStabil : undefined}
            onRewind={m.role === 'user' && sessionId && !m.id.startsWith('u-') && stream.status !== 'working' ? rewindFor(m.id) : undefined}
          />
          </div>
          </Fragment>
        ))}
        <ContextualFollowups key={sessionId} config={raekkeConfig} sessionId={sessionId}
          messageId={sessions.messages.at(-1)?.id} busy={runLever || bgActive || afslutterSvarPacing} enabled={!!chatFlow.state.followups_enabled} onSend={resendStabil} />
        {/* Den levende tur tegnes fra det øjeblik den kører — også før den
            første blok findes, så turens hoved kan stå der med det samme.
            (Bjørn 17/10-2026: «tur hoved … skal være der osse uden tool
            kald».) Gaten krævede før en blok eller midlertidig tekst, så
            hovedet manglede netop i turens første øjeblik. */}
        {streaming && stream.activeRunId ? <ChatFlowOnboarding runId={stream.activeRunId} streaming model={primaryChatModel} /> : null}
        {/* Autonomt wakeup-run: token-stream live mens det kører. Når det er
            færdigt (status≠working) overtager serverens persisterede besked via
            refresh — så vi undgår dobbelt-render. ÉN kilde pr. run: undertryk
            follow-renderen hvis svaret allerede står i transcript'en (server/bro). */}
        {!streaming && bgActive && followState.status === 'working' && (followState.blocks.length > 0 || !!followState.provisionalText) && !followAlreadyInTranscript && (
          <MessageRow presentation="chat" chatMode={followedChatMode} status={followState.status}
            workingStep={followState.workingStep} runId={followedRunId} turStart={followState.turStart} turId={followState.turId} turSlut={followState.turSlut}
            role="assistant" blocks={liveChatBlokke(followState)} density="compact" streaming
            finalAnswerStarted={followState.finalAnswerStarted || followState.svarLaast} arbejdeEfterSvar={followState.arbejdeEfterSvar} rundeEtiketter={followState.rundeEtiketter}
            tankeResumeer={followState.tankeResumeer} config={raekkeConfig}
            tokens={followState.usage.output} />
        )}
        {!streaming ? <ChatFlowSuggestion streaming={false}
          onboardingActive={!chatFlow.state.onboarding_seen} /> : null}
        {/* Scroll-ankeret: det ENESTE browseren må forankre til (overflow-anchor,
            styles/transcript-ydelse.css). Står man i bund, holdes det i bund —
            uanset hvad der vokser ovenover. Er man rullet op, er det ude af syne,
            og intet flytter sig. */}
        <div className="bund-anker" aria-hidden="true" />
      </div>
      </FladeStemmerContext.Provider>
      </WidgetPrompt.Provider>
      </div>

      <div className="composer-area">
        <GenoptagelsesVarsel />
        <div className="composer-notices">
          {/* FALLBACK (31/10-2026). Kortet bor i samtalen som en
              `approval_request`-raekke (DEL 3, se grenen ovenfor). Men raekken
              er ikke garanteret til stede: den hentes af `refreshMessages`, og
              nogle godkendelser persisteres slet ikke. Saa længe den mangler,
              bærer dette kort svaret — ellers forsvinder spoergsmaalet, og det
              maalte vi: Bjoern saa intet kort i PWA'en. */}
          {stream.pendingApproval && (
            <GodkendelsesKort sessionId={sessionId ?? null} />
          )}
          {/* pause_and_ask hører HER, ikke i tråden (9/11-2026). Bjørn: «det er
              inline så det ruller med transcriptet». Spørgsmålet skal stå fast
              over composeren indtil han svarer — se `PauseAskKort`. */}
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
          {stream.status === 'error' && stream.canonicalError && stream.canonicalError.kind ? (
            // Fase 2: rig ErrorCard når fejlen har en kanonisk kind; ellers fallback nedenfor.
            <ErrorCard
              error={stream.canonicalError}
              onDismiss={() => stream.clearError()}
              onRetry={stream.canonicalError.retryable ? () => {
                const text = sidsteBrugerTekst()
                stream.clearError()
                if (text.trim()) resend(text)
              } : undefined}
              redning={redning}
            />
          ) : stream.status === 'error' && stream.streamError && (
            <ErrorBanner
              message={stream.streamError.message}
              severity={stream.streamError.severity}
              fixHint={stream.streamError.fixHint}
              onDismiss={() => stream.clearError()}
              onRetry={stream.streamError.retryable ? () => {
                const last = [...visibleMessages].reverse().find((m) => m.role === 'user')
                const text = Array.isArray(last?.content)
                  ? last!.content.map((b) => (b.type === 'text' ? b.text : '')).join('')
                  : ''
                stream.clearError()
                if (text.trim()) resend(text)
              } : undefined}
            />
          )}
        </div>
        <JumpToLatest synlig={!scroll.atBottom} live={streaming || (bgActive && followState.status === 'working')} ulaeste={scroll.unread} onClick={() => melder('til-bund')} />
        <TilbagespolBanner fjernet={tilbage.tilbagespolet?.fjernet ?? null} fejl={tilbage.fejl} onFortryd={() => void tilbage.fortryd()} onLuk={tilbage.glem} />
        <KoeChip
          items={koe.items} busy={runLever} kanSteer={!!(stream.activeRunId ?? followState.activeRunId ?? bgRunId)} error={koe.error} online={online}
          onRediger={koe.rediger} onFjern={koe.fjern} onFlyt={koe.flyt} onSendNu={(id) => { void koe.sendNu(id) }}
        />
        {composer}
      </div>
        </div>
        {jobsRude}
      </div>
    </div>
    {nySideOpgave !== null && (
      <SideOpgaveDialog
        config={cfgSkinne}
        startTekst={nySideOpgave}
        onClose={() => setNySideOpgave(null)}
        onOprettet={() => {
          // Vis den nye opgave med det samme — samme adfaerd som i CodeView.
          setSideOpgaveOpen(true)
        }}
      />
    )}
    </VisningContext.Provider>
  )
}

/** Foerste godkendelses-blok fra en persisteret raekke.
 *
 *  Serveren gemmer `content_json` som en LISTE af blokke. En tom eller
 *  ukendt form maa ikke kaste under render — en enkelt daarlig raekke ville
 *  ellers tage hele transcriptet med sig. */

