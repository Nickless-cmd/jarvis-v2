import { makestyles } from './chatScreenStyles'
import { useGenoptagelsesVarsel } from './useGenoptagelsesVarsel'
import { useChatLifecycle } from './useChatLifecycle'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Alert, AppState, BackHandler, Linking, Modal, Pressable, Text, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { laesPins, skiftPin } from '../lib/pinnedMessages'
import { byggeKontekster, type KontekstSlags } from '../lib/recentContexts'
import { deling } from '../lib/shareModule'
import { tolkDeling, kanModtage, type DeltIntent } from '../lib/shareIntake'
import { getDeviceLocation, loadPrecision, precisionLabel, type LocationPrecision } from '../lib/location'
import { gemSomHukommelse } from '../lib/memoryApi'
import * as Clipboard from 'expo-clipboard'
import { getOrCreateDeviceIdentity } from '../lib/deviceIdentity'
import { haptik } from '../lib/haptics'
import { laesIndstillinger, gemIndstillinger, tilStreamFelter, STANDARD, type ChatIndstillinger } from '../lib/chatSettings'
import { hentSessionPermission, saetSessionPermission } from '../lib/sessionPermission'
import { ChatSearchBar } from '../components/ChatSearchBar'
import { ChatSettingsSheet } from '../components/ChatSettingsSheet'
import { useKeyboardHeight } from '../lib/useKeyboardHeight'
import { useConnectivity } from '../lib/useConnectivity'
import { ApprovalCard } from '../components/ApprovalCard'
import { Composer } from '../components/Composer'
import { KantFade } from '../components/KantFade'
import { ResearchStatus } from '../components/ResearchStatus'
import { arbejdslinjeTekst } from '../lib/arbejdslinje'
import { visibleStreamBlocks } from '../lib/streamReducer'
import { activePauseAsk, withoutPauseAsk } from '../lib/pauseAsk'
import { medOprindeligtIndeks } from '../lib/renderAck'
import { PauseAndAskCard } from '../components/PauseAndAskCard'
import { stopReading } from '../lib/readAloud'
import { useCompanionVoice } from './useCompanionVoice'
import { useComposerDictation } from '../lib/useComposerDictation'
import { VoiceOverlay } from '../components/VoiceOverlay'
import type { PersistedBlock } from '../lib/persistedBlocks'
import { ErrorBanner } from '../components/ErrorBanner'
import { ErrorCard } from '../components/ErrorCard'
import { OfflineNotice } from '../components/OfflineNotice'
import { GreetingHero } from '../components/GreetingHero'
import { MessageList, type MessageListHandle } from '../components/MessageList'
import { WidgetPrompt } from '../components/WidgetFlade'
import { ScrollToBottom } from '../components/ScrollToBottom'
import { KoeChip } from '../components/KoeChip'
import { useFollowupQueue, type FollowupItem } from '../lib/useFollowupQueue'
import { TilbagespolBanner } from '../components/TilbagespolBanner'
import { GenoptagelsesBanner } from '../components/GenoptagelsesBanner'
import { KodeLaastBanner } from '../components/KodeLaastBanner'
import { erKodeLaast } from '../lib/kodeLaast'
import { erLevendeAfloest } from '../lib/levendeAfloest'
import { useNyeBeskeder } from '../lib/useNyeBeskeder'
import { useRoutineUpdates } from '../lib/useRoutineUpdates'
import { useVisning, type Visning } from '../lib/visning'
import { useOpmaerksomhedsPoll } from '../lib/opmaerksomhed'
import { ModelPicker, type ModelChoice } from '../components/ModelPicker'
import { PermissionPicker, type ApprovalMode } from '../components/PermissionPicker'
import { SidePanel } from '../components/SidePanel'
import { SettingsScreen } from './SettingsScreen'
import { CameraCapture, type CapturedPhoto } from './CameraCapture'
import { AttachMenu } from '../components/AttachMenu'
import { pickDocuments, pickImagesFromGallery } from '../lib/imagePicker'
import { describeUploadError } from '../lib/uploadError'
import { cardSpacerStyle } from '../lib/floatingClearance'
import { useActivityFeed } from './useActivityFeed'
import { CompanionFrame, useCompanion, type Navigation } from '../companion/Companion'
import { SensesScreen } from './SensesScreen'
import { ArtifactsScreen } from './ArtifactsScreen'
import { BillederScreen } from './BillederScreen'
import { WorkspacePicker } from '../components/WorkspacePicker'
import { saetSessionWorkspace } from '../lib/workspaceApi'
import { ActivityCenterScreen } from './ActivityCenterScreen'
import { cancelActiveRun, cancelRunById, compactNow, deleteSession, getActiveRunSnapshot, getContextUsage, getGitStatus, getActiveRuns, renameSession, setSessionFlags, steerRun, uploadAttachment, type ContextUsage, type GitStatus, spolTilbage, fortrydTilbagespoling, afgoerNotifikation, setNotifikation, type Notifikation } from '../lib/apiClient'
import { computeUnread } from '../lib/sessionStatus'
import { useSessionOpener } from './useSessionOpener'
import { loadLastSeen } from '../lib/lastSeen'
import { bubble } from '../lib/bubbleModule'
import { submitNotificationReply } from '../lib/push'
import { computeRuntimePolicy } from '../lib/mobileRuntimePolicy'
import { loadBatterySaver } from '../lib/batteryPrefs'
import { enqueueOutboxItem, loadOutbox } from '../lib/offlineOutbox'
import { intentFromUrl, type MobileIntent } from '../lib/deepLink'
import { popRoute, pushRoute, topRoute, type MobileRoute, type MobileRouteName } from '../lib/mobileRoutes'
import { useAuth } from '../state/AuthContext'
import { useSessions } from '../state/SessionContext'
import { useStream } from '../state/StreamContext'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme } from '../theme/ThemeContext'
import { RemoteCodeBar } from '../components/RemoteCodeBar'
import { useRemoteCode } from './useRemoteCode'
import { useFladeLogSender } from '../lib/fladeLog'
import { composerBottomInset } from '../lib/composerClearance'

interface ChatScreenProps {
  kontekst?: ContextUsage | null
  companion?: Navigation
  /** Stiger når TopBars menu-knap trykkes — åbner sidepanelet. */
  openPanelSignal?: number
  /** Stiger når sync-knappen trykkes. */
  syncSignal?: number
  /** Kaldes når opdateringen er FÆRDIG — så knappen kan holde op med at snurre. */
  onSyncDone?: () => void
  /** Melder kontekst-fyldet op til headerens ring. Null = intet at vise. */
  onKontekst?: (brug: ContextUsage | null) => void
  /** Stiger når «Komprimér kontekst» vælges i tre-prik menuen. */
  compactSignal?: number
  /** Står vi i code-fladen? Panelet bruger det til at vende sit felt. */
  kodeTilstand?: boolean
  onSkiftFlade?: (tilKode: boolean) => void
  /** Titel og git-tilstand OP til code-headeren. Null = intet at vise. */
  onKodeKontekst?: (v: { titel: string; git: GitStatus | null }) => void
  /** Stiger når titlen i headeren trykkes — åbner workspace-vælgeren. */
  workspaceSignal?: number
  /** Headerens samlede højde (`insets.top + headerHeight`) — se MessageList. */
  topInset?: number
  /** Samtalens visning meldes op til topbjælkens menu. */
  onVisning?: (v: Visning) => void
  /** Menuens valg — et ønske med løbenummer, så samme valg to gange også virker. */
  visningOenske?: { v: Visning; n: number } | null
}

export function ChatScreen({
  companion, kontekst, openPanelSignal = 0, syncSignal = 0, onSyncDone, onKontekst, compactSignal = 0,
  kodeTilstand = false, onSkiftFlade, onKodeKontekst, workspaceSignal = 0, onVisning, visningOenske, topInset = 0,
}: ChatScreenProps) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { config } = useAuth()
  const [changing, setChanging] = useState(false)
  const shell = useCompanion(config, !!companion, companion?.active)
  const { begin, home } = shell
  const back = () => {
    setSoegAaben(false)
    shell.back()
    if (kodeTilstand && !changing && !arbejder && !serverBusy && !pendingAttachments.length) onSkiftFlade?.(false)
  }
  const sessions = useSessions()
  const stream = useStream()
  useFladeLogSender(config, stream.state.activeRunId)

  const [genoptagelse, setGenoptagelse] = useGenoptagelsesVarsel(config, sessions.activeId, stream.state.status)

  const [panelOpen, setPanelOpen] = useState(false)

  // Fladens art ÉT sted. Fire kaldesteder henter sessioner, og de skal alle
  // fire spoerge om det samme - ellers ville en omdoebning i code-fladen
  // hente chat-listen tilbage og se ud som om samtalen forsvandt.
  const art: 'chat' | 'code' = kodeTilstand ? 'code' : 'chat'

  const opretSession = (...activate: [] | [(id: string) => void]) =>
    sessions.create(config!, kodeTilstand ? 'Kode-session' : 'Ny samtale', art, ...activate)


  // TopBar ejer toppen (ChatGPT-paritet): ChatScreens egen header er fjernet.
  // Den bar LivenessRing + ConnectionPill, men ventetegnet står nu INLINE i
  // tråden som ChatGPT gør det — derfor er ringen ikke længere nødvendig, og
  // to bjælker om samme areal var det der gav «hoppen» ved tilstandsskift.
  useEffect(() => {
    if (openPanelSignal > 0) setPanelOpen(true)
  }, [openPanelSignal])

  // Sync-knappen skal GØRE noget i begge rum. I Snak henter den sessionerne
  // igen; spinneren stopper først når hentningen er færdig, så knappen aldrig
  // lyver om at være i gang.
  useEffect(() => {
    if (syncSignal <= 0 || !config) return
    let alive = true
    void sessions
      .refresh(config, art)
      .catch(() => {})
      .finally(() => {
        if (alive) onSyncDone?.()
      })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [syncSignal])
  // Git-tilstanden bag code-headerens kontekstlinje OG diff-badgen over
  // komponisten. Kun i code-fladen: i chat er den hverken relevant eller
  // gratis - det er et subprocess-kald pr. opslag.
  //
  // TO KADENCER. Bjoern: badgen skal vises «fra foerste aendring han laver».
  // Arbejdstraeet aendrer sig praecis mens han arbejder, og stort set aldrig
  // naar han ikke goer - saa en fast puls er enten for langsom til at fange
  // den foerste aendring eller for dyr resten af tiden.
  //
  // 4 sekunder mens der streames, 20 naar der ikke goer.
  //
  // Det sidste kald naar streamen slutter kommer GRATIS: `arbejder` staar i
  // afhaengighederne, saa effekten koerer om og henter med det samme naar den
  // skifter. Det er vigtigt - det sidste vaerktoejskald kan skrive EFTER det
  // sidste tick, og uden den hentning ville badgen staa med et forkert tal
  // indtil naeste puls.
  const [git, setGit] = useState<GitStatus | null>(null)
  // Hvor arbejdet foregaar. Kommer fra sessionen (dvs. det desk sidst brugte)
  // og kan saettes direkte fra vaelgeren.
  const [ws, setWs] = useState<{ kind: 'container' | 'workstation'; root: string }>(
    { kind: 'container', root: 'repo' },
  )
  const [wsAaben, setWsAaben] = useState(false)
  useEffect(() => { if (workspaceSignal > 0) setWsAaben(true) }, [workspaceSignal])
  const arbejder = stream.state.status === 'working'
  useEffect(() => {
    if (!config || !kodeTilstand) { setGit(null); return }
    if (changing || companion) return // Git-badgen findes kun i den klassiske header.
    let stoppet = false
    const hent = () => {
      getGitStatus(config, ws.kind, ws.root)
        .then((g) => { if (!stoppet) setGit(g) })
        // Tavs, og NULSTIL. Et frossent difftal er vaerre end intet: man ville
        // tro der laa uafsluttet arbejde som for laengst er committet.
        .catch(() => { if (!stoppet) setGit(null) })
    }
    hent()
    const t = setInterval(hent, arbejder ? 4_000 : 20_000)
    return () => { stoppet = true; clearInterval(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, kodeTilstand, arbejder, ws.kind, ws.root, changing, !!companion])

  // OPSAMLING AF VENTENDE GODKENDELSER (20/9-2026).
  //
  // Kortet kom før kun ud af streamen, så det fandtes udelukkende på den enhed
  // der tilfældigvis streamede kørslen. Bjørn samme aften: «jeg måtte tænde
  // testtelefonen for at få det kort som hverken desk eller min egen mobil
  // viste». Testtelefonen var hægtet på den samtale; hans egen var ikke, og så
  // fandtes kortet ikke for den.
  //
  // Hurtigt mens en tur arbejder, roligt ellers — et kort kan opstå i en helt
  // anden samtale end den han står i, så der skal spørges uanset.
  useEffect(() => {
    if (!config) return
    let stoppet = false
    const hent = () => { if (!stoppet) void stream.opsamlVentende(config) }
    hent()
    const t = setInterval(hent, arbejder ? 4_000 : 15_000)
    return () => { stoppet = true; clearInterval(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, arbejder])

  const aktivTitel = (sessions.sessions ?? []).find((x) => x.id === sessions.activeId)?.title || ''
  useEffect(() => {
    onKodeKontekst?.({ titel: aktivTitel, git })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aktivTitel, git])

  // Kontekst-ringen i headeren. Tallet er BACKEND-autoritativt: desk prøvede
  // først at regne det ud af `stream.usage.input + cacheHit` og fik en ring
  // der aldrig faldt, fordi det tal indeholder systemprompten. Her spørges
  // serveren om transcript-fyldet siden sidste komprimering — dét tal falder.
  //
  // Hvert 12. sekund, ikke hvert 2,5. Ringen skal vise hvor man er, ikke
  // tælle tokens; en hurtigere puls ville koste et kald pr. bruger uden at
  // ændre et eneste ciffer man kan nå at se.
  useEffect(() => {
    const sid = sessions.activeId
    // Kun i code-fladen — som git-tilstanden. Et opslag der aldrig vises er
    // et kald pr. 12. sekund pr. bruger for ingenting.
    if (!config || !sid || !kodeTilstand || changing || sessions.activeSession?.kind === 'chat') { onKontekst?.(null); return }
    let stoppet = false
    const hent = () => {
      getContextUsage(config, sid)
        .then((brug) => { if (!stoppet) onKontekst?.(brug) })
        // Tavs: en ring der ikke kan hentes skal FORSVINDE, ikke fryse paa
        // et gammelt tal. Et frossent tal er vaerre end intet tal.
        .catch(() => { if (!stoppet) onKontekst?.(null) })
    }
    hent()
    const t = setInterval(hent, 12_000)
    return () => { stoppet = true; clearInterval(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, sessions.activeId, kodeTilstand, changing])

  useEffect(() => {
    if (compactSignal <= 0 || !config || !sessions.activeId) return
    void compactNow(config, sessions.activeId).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [compactSignal])

  // Session-panel live-status: arbejder-prik (active-runs mens panel åbent) + ulæst.
  const [activeRunIds, setActiveRunIds] = useState<string[]>([])
  const [lastSeen, setLastSeen] = useState<Record<string, number>>({})
  useEffect(() => { void loadLastSeen().then(setLastSeen) }, [])
  useEffect(() => {
    if (!panelOpen || !config) return
    let cancelled = false
    const tick = () => { void getActiveRuns(config).then((ids) => { if (!cancelled) setActiveRunIds(ids) }).catch(() => undefined) }
    tick()
    const id = setInterval(tick, 2500)
    return () => { cancelled = true; clearInterval(id) }
  }, [panelOpen, config])
  const unreadIds = useMemo(() => computeUnread(sessions.sessions ?? [], lastSeen, sessions.activeId),
    [sessions.sessions, lastSeen, sessions.activeId])
  const listRef = useRef<MessageListHandle>(null)
  /** En widget bad om at sige noget i samtalen.
   *
   *  Teksten er FAERDIG-MAERKET af serveren (`[fra widget «…»] …`) og sendes som
   *  den er — formatet har ÉN kilde, saa mobil og desk ikke kan drive fra
   *  hinanden. Staaende regel (Bjoern 3/10-2026): alt der ikke er skrevet fra
   *  composeren skal vaere maerket, og maerket staar derfor i selve beskeden —
   *  ikke i et felt en klient kunne glemme at vise. `WidgetFlade` sender slet
   *  ikke uden maerke. */
  //: `sendNu` defineres 600 linjer laengere nede, og provideren skal monteres
  //: foer den. En ref loeser raekkefoelgen uden at flytte noget: callbacken har
  //: stabil identitet, saa WebView'en ikke gentegnes (det ville nulstille
  //: widget'ens egen tilstand midt i en betjening).
  const sendNuRef = useRef<((t: string) => Promise<void>) | null>(null)
  const widgetPrompt = useCallback((markeretTekst: string) => {
    const t = markeretTekst.trim()
    // (14/11/2026) Fladen faar et UDFALD. `delivered` lover AFLEVERING, ikke
    // succes: `sendNuRef` er en Promise, saa turen koerer videre efter dette
    // svar og dens fejl opstaar bagefter. Samme graense som i desk.
    if (!t) return { status: 'failed' as const, kode: 'empty_action' as const, besked: '', retryable: false }
    if (!sendNuRef.current) {
      return { status: 'failed' as const, kode: 'component_unavailable' as const, besked: '', retryable: false }
    }
    void sendNuRef.current(t)
    return { status: 'delivered' as const, retryable: false as const }
  }, [])
  // Rul-til-bunden: vises naar man har rullet OP i traaden. Listen er inverteret,
  // saa offset 0 = nederst ved det nyeste. Taerskel paa en halv skaerm — under det
  // er man reelt stadig i bunden, og en knap ville bare staa og blinke.
  const [scrolledUp, setScrolledUp] = useState(false)
  // Chatboble: kun vis "flyt til boble"-knap hvis enheden understøtter Bubbles API.
  const [bubbleSupported, setBubbleSupported] = useState(false)
  useEffect(() => { void bubble.isSupported().then(setBubbleSupported) }, [])
  const onScrollOffset = (fromBottom: number) => {
    const up = fromBottom > 260
    setScrolledUp((prev) => (prev === up ? prev : up))
  }
  // Rul-til-bunden har to pladser: SVÆVENDE over komponisten når den hviler,
  // og INDE I komponistens knapperække mens man skriver. Ellers ville den
  // flydende knap lægge sig oven på den tekst man er i gang med.
  const [composerFocused, setComposerFocused] = useState(false)
  const jumpToBottom = useCallback(() => {
    listRef.current?.jumpBottom()
    setScrolledUp(false)
  }, [])
  // Dit eget svar starter → til bund (Claude Desktops pin, §10). Kun ved
  // overgangen: har man scrollet op MENS det kører, respekteres det.
  const arbejdedeFoer = useRef(false)
  useEffect(() => {
    const nu = stream.state.status === 'working'
    if (nu && !arbejdedeFoer.current) jumpToBottom()
    arbejdedeFoer.current = nu
  }, [stream.state.status, jumpToBottom])
  // Visningen (normal/Tænkning/Alt) — pr. samtale på serveren (Claude Desktop §1).
  const { visning, skift: skiftVisning } = useVisning(config, sessions.activeId)
  // Tilstands-hjernen: én poller for topbjælkens prik og sidepanelets linje.
  useOpmaerksomhedsPoll(config ?? null, sessions.activeId ?? null)
  useEffect(() => { onVisning?.(visning) }, [visning]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (visningOenske) void skiftVisning(visningOenske.v) }, [visningOenske?.n]) // eslint-disable-line react-hooks/exhaustive-deps
  const [appState, setAppState] = useState(AppState.currentState)
  const remote = useRemoteCode(config, kodeTilstand, appState === 'active', sessions, changing)
  // Mobile clients can only reopen Code sessions shared from Desk.
  const enhedsRegelLukker = remote.remoteOnly || !!companion
  const kodeLaast = erKodeLaast({ kodeTilstand, enhedsRegelLukker, aktivSessionId: sessions.activeId })

  // Spol tilbage + fortryd (Claude Desktop §8). Beskederne arkiveres på
  // serveren; fortryd lukker ved næste besked og ved samtaleskift.
  const [tilbagespolet, setTilbagespolet] = useState<{ rewindId: string; fjernet: number } | null>(null)
  const [spolFejl, setSpolFejl] = useState('')
  useEffect(() => { setTilbagespolet(null); setSpolFejl('') }, [sessions.activeId])
  const spolTilbageHertil = async (messageId: string) => {
    if (!config || !sessions.activeId) return
    setSpolFejl('')
    try {
      const r = await spolTilbage(config, sessions.activeId, messageId)
      setTilbagespolet({ rewindId: r.rewind_id, fjernet: r.fjernet })
      setIndsaet((p) => ({ tekst: r.tekst, n: p.n + 1, erstat: true }))
      await sessions.select(config, sessions.activeId)
    } catch (e) {
      setSpolFejl(e instanceof Error ? e.message : 'Kunne ikke spole tilbage')
    }
  }
  const fortrydSpol = async () => {
    if (!config || !sessions.activeId || !tilbagespolet) return
    try {
      await fortrydTilbagespoling(config, sessions.activeId, tilbagespolet.rewindId)
      setTilbagespolet(null)
      setIndsaet((p) => ({ tekst: '', n: p.n + 1, erstat: true }))
      await sessions.select(config, sessions.activeId)
    } catch (e) {
      setSpolFejl(e instanceof Error ? e.message : 'Kunne ikke fortryde')
    }
  }
  // «Nye beskeder»: første besked man ikke har set (Claude Desktop §10).
  const messageIds = useMemo(() => sessions.messages.map(m => String(m.id)), [sessions.messages])
  const nyeFra = useNyeBeskeder(sessions.activeId ?? null, messageIds, !scrolledUp)
  const [modalStack, setModalStack] = useState<MobileRoute[]>([])
  const [isOwner, setIsOwner] = useState(false)
  const [inHousehold, setInHousehold] = useState(false)
  const [activityRuns, setActivityRuns] = useState<import('../lib/apiClient').ActiveRunSnapshot[]>([])
  const [outboxCount, setOutboxCount] = useState(0)
  const { presence, notifikationer, notifFejl, hentNotifikationerNu } = useActivityFeed(config)
  const openRoute = useCallback((name: MobileRouteName) => {
    setModalStack((stack) => pushRoute(stack, { name }))
  }, [])
  const closeTopRoute = useCallback(() => {
    setModalStack((stack) => popRoute(stack))
  }, [])
  const isRouteOpen = useCallback((name: MobileRouteName) => topRoute(modalStack)?.name === name, [modalStack])

  const activityVisible = isRouteOpen('activity') && appState === 'active'
  const [activityReload, setActivityReload] = useState(0)
  useEffect(() => {
    if (!activityVisible || !config) return
    let cancelled = false
    const refresh = () => {
      void getActiveRunSnapshot(config).then(rows => {
        if (!cancelled) setActivityRuns(rows)
      }).catch(() => undefined)
      void loadOutbox(config).then(items => { if (!cancelled) setOutboxCount(items.length) })
    }
    refresh()
    const timer = setInterval(refresh, 10000)
    return () => { cancelled = true; clearInterval(timer) }
  }, [config, activityVisible, activityReload])

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (!modalStack.length) {
        if (!companion?.active || home || panelOpen) return false
        if (soegAaben) { setSoegAaben(false); return true }
        back()
        return true
      }
      closeTopRoute()
      return true
    })
    return () => sub.remove()
  }, [closeTopRoute, modalStack.length, companion?.active, home, panelOpen, back])
  // `svar.ok` — ikke kun catch. Serveren KASTER ikke ved en almindelig fejl
  // (kortet allerede besvaret); den svarer {ok: false, fejl: "..."}, og
  // posten skal blive stående så brugeren kan se hvorfor.
  const afgoerNotif = useCallback((id: string, approved: boolean) => {
    if (!config) return Promise.resolve({ ok: false, fejl: 'Ikke forbundet.' })
    return afgoerNotifikation(config, id, approved)
  }, [config])

  const [pendingAttachments, setPendingAttachments] = useState<
    { id: string; uploadId?: string; uri: string; name: string; mime: string; status?: 'uploading' | 'ready' | 'error'; progress?: number }[]
  >([])
  const { routed, handleSelectSession } = useSessionOpener({
    config, sessions, changing, hasAttachments: !!pendingAttachments.length,
    code: kodeTilstand, onSkiftFlade, begin, setPanelOpen, setLastSeen,
  })
  const aabnNotif = useCallback(async (p: Notifikation) => {
    if (p.session_id) {
      if (!await handleSelectSession(p.session_id)) return
      closeTopRoute()
    }
    if (config && !p.foraeldet) void setNotifikation(config, p.id).then(hentNotifikationerNu).catch(() => undefined)
  }, [config, handleSelectSession, closeTopRoute, hentNotifikationerNu])

  const routeIntent = useCallback(async (intent: MobileIntent | null) => {
    if (!intent || !config) return
    if ('sessionId' in intent && intent.sessionId) {
      if (!await handleSelectSession(intent.sessionId)) return
    } else {
      routed.current = true
      begin()
    }
    if (intent.kind === 'run' || intent.kind === 'approval') openRoute('activity')
    else if (intent.kind === 'artifact') openRoute('artifacts')
    else if (intent.kind === 'memory' || intent.kind === 'settings') openRoute('settings')
  }, [config, openRoute, handleSelectSession, begin])

  useEffect(() => {
    const openUrl = ({ url }: { url: string }) => routeIntent(intentFromUrl(url))
    const sub = Linking.addEventListener('url', openUrl)
    return () => sub.remove()
  }, [routeIntent])
  const latestRoute = useRef(routeIntent)
  latestRoute.current = routeIntent
  useEffect(() => {
    let live = true
    void Linking.getInitialURL().then(url => {
      if (live && url && !routed.current) latestRoute.current(intentFromUrl(url))
    }).catch(() => undefined)
    return () => { live = false }
  }, [])
  const [cameraOpen, setCameraOpen] = useState(false)
  const [attachMenuOpen, setAttachMenuOpen] = useState(false)
  const [displayName, setDisplayName] = useState('Jarvis')
  const [modelChoices, setModelChoices] = useState<ModelChoice[]>([])
  const [modelPickerOpen, setModelPickerOpen] = useState(false)
  const [permissionPickerOpen, setPermissionPickerOpen] = useState(false)
  // Indstillinger PR. SAMTALE. Én samtale kan handle om kode og en anden om
  // aftaler; de har ikke brug for samme model eller samme værktøjs-omfang.
  const [chatCfg, setChatCfg] = useState<ChatIndstillinger>(STANDARD)
  const [chatCfgOpen, setChatCfgOpen] = useState(false)
  const [soegAaben, setSoegAaben] = useState(false)
  const insets = useSafeAreaInsets()
  const [pins, setPins] = useState<string[]>([])
  // Kontekst-striben i vedhæft-fladen. Tilstanden hentes når fladen ÅBNES —
  // ikke løbende: en tilladelse man lige har ændret skal være med, men en
  // baggrunds-poll af udklipsholderen ville være at lytte uopfordret.
  const [ctxPraecision, setCtxPraecision] = useState<LocationPrecision>('off')
  const [ctxUdklip, setCtxUdklip] = useState(false)
  const [indsaet, setIndsaet] = useState<{ tekst: string; n: number; erstat?: boolean }>({ tekst: '', n: 0 })
  const [enhedsNavn, setEnhedsNavn] = useState('')
  const connectivity = useConnectivity(config ?? null)
  // Server-side run-status for den aktive session (delt sandhed via /chat/active-
  // runs). Forhindrer at man sender ind i et kørende svar (= nudge-swallow,
  // "han reagerer ikke"), og henter svaret når runnet er færdigt. Matcher
  // Claude/ChatGPT: composeren viser "stop" mens serveren arbejder.
  const [serverBusy, setServerBusy] = useState(false)
  const [activeRunId, setActiveRunId] = useState('')
  useRoutineUpdates(config, sessions.activeId, appState === 'active',
    (messages) => { if (sessions.activeId) sessions.mergeRoutineUpdates(sessions.activeId, messages) },
    () => sessions.newChat())
  const [batterySaver, setBatterySaver] = useState(false)
  const serverBusyRef = useRef(false)
  const pollSidRef = useRef<string | null>(null)
  const keyboardHeight = useKeyboardHeight()
  // Løft composeren op over tastaturet med fuld tastaturhøjde. (Tidligere
  // trak vi insets.bottom fra, men keyboardHeight inkluderer allerede
  // navigationslinjen i edge-to-edge → det dobbelt-fratrak og lod composeren
  // ligge lidt skjult. Fuld højde sikrer den altid er fri af tastaturet.)
  const liftPadding = keyboardHeight
  // Komponisten SVÆVER over indholdet. Godkendelses- og fejlkort ligger i den
  // almindelige kolonne og endte derfor UNDER den — Bjørn kunne se kortet, men
  // ikke nå knapperne (3. sept.). Vi måler komponistens faktiske højde frem for
  // at gætte en konstant: den skifter mellem hvileform, arbejdsform og
  // vedhæftnings-chips, og et fast tal ville være forkert i mindst én af dem.
  const [composerHeight, setComposerHeight] = useState(96)

  const policy = computeRuntimePolicy({
    appState,
    connectivity,
    activeRun: stream.state.status === 'working' || serverBusy,
    userViewingActiveSession: true,
    batterySaver
  })

  useEffect(() => {
    void loadBatterySaver().then(setBatterySaver)
  }, [])

  useChatLifecycle({
    config, sessions, stream, routeIntent, routed, setChanging, connectivity, art, kodeTilstand, onSkiftFlade,
    setOutboxCount, setDisplayName, setIsOwner, setInHousehold, setModelChoices, setWs,
    setAppState, setBatterySaver, setServerBusy, setActiveRunId, serverBusy, activeRunId,
    serverBusyRef, pollSidRef, policy,
  })

  // Greeting vises når chatten er tom (opstart / ny samtale) — som på desktop.
  const showGreeting = companion ? home : sessions.messages.length === 0 && !sessions.loading

  useEffect(() => {
    let levende = true
    const sid = sessions.activeId
    if (!sid) { setChatCfg(STANDARD); return }
    laesIndstillinger(sid)
      .then((c) => { if (levende) setChatCfg(c) })
      .catch(() => { if (levende) setChatCfg(STANDARD) })
    // SERVEREN ER KILDEN til tilladelses-niveauet (Bjørn 20/9-2026).
    //
    // Før havde telefonen sit eget svar i SecureStore og desk sit i
    // localStorage, pr. samtale — så to klienter kunne vise hver sin sandhed,
    // mens runnet kørte med den ene. Stod desk på fuld adgang og telefonen på
    // «spørg først», svarede serveren ud fra hvad den ene havde sendt med.
    //
    // Nu arver telefonen samtalens niveau. Er serveren tavs (offline), bliver
    // det lokale valg stående — vi nulstiller ikke til «spørg først» i utide,
    // for det ville se ud som et valg brugeren ikke traf.
    if (config) {
      hentSessionPermission(config, sid)
        .then((mode) => {
          if (!levende) return
          const spoergFoerst = mode === 'ask'
          setChatCfg((current) => ({ ...current, spoergFoerst }))
          // Spejl serverens svar lokalt, så offline-visning er den samme.
          void gemIndstillinger(sid, { spoergFoerst }).catch(() => undefined)
        })
        .catch(() => undefined)
    }
    return () => { levende = false }
  }, [sessions.activeId, config?.apiBaseUrl]) // eslint-disable-line react-hooks/exhaustive-deps

  const ensureSessionAndSend = async (text: string, requireReceipt = false) => {
    begin()
    if (!config) throw new Error('Log ind igen')
    if (kodeLaast || changing) throw new Error('Vælg først en delt samtale i Code.')
    if (requireReceipt && (connectivity === 'offline' || stream.state.status === 'working' || serverBusy)) throw new Error('Indsat tekst er gemt. Send når forbindelsen og samtalen er klar.')
    setTilbagespolet(null) // fortryd lukker ved næste besked (Claude Desktop §8)
    setSpolFejl('')
    if (pendingAttachments.some((a) => a.status === 'uploading')) throw new Error('Vent på vedhæftningerne')
    // Uploadene er FÆRDIGE her (en igangværende upload er afvist ovenfor), så
    // deres `attachment_id` kan hentes straks. Blokkene bygges derfor allerede
    // nu og følger med ind i den optimistiske besked. Uden dem stod brugerens
    // billede tomt indtil serveren havde persisteret beskeden — altså til
    // run-slut (målt 27/9-2026).
    const readyAttachments = pendingAttachments.filter((a) => a.status !== 'error' && a.status !== 'uploading')
    const attachmentIds = readyAttachments.length
      ? readyAttachments.map((a) => a.uploadId ?? a.id)
      : undefined
    const attachmentBlocks: PersistedBlock[] = readyAttachments.map((a) => ({
      type: a.mime?.startsWith('image/') ? 'image' : 'file',
      attachment_id: a.uploadId ?? a.id,
      filename: a.name,
      mime_type: a.mime,
    }))
    if (connectivity === 'offline') {
      if (!sessions.activeId) {
        Alert.alert('Offline', 'Åbn en eksisterende samtale før du køer en besked offline.')
        throw new Error('Offline uden en aktiv samtale')
      }
      await enqueueOutboxItem({
        kind: 'chat_message',
        sessionId: sessions.activeId,
        text,
        attachmentIds,
        attachmentBlocks,
        controls: tilStreamFelter(chatCfg, kodeTilstand),
      }, config)
      setOutboxCount((await loadOutbox(config)).length)
      setPendingAttachments([])
      return
    }
    // Svarer han allerede, lægges beskeden i KØ og sendes når svaret er
    // færdigt (19/9-2026, som desk). Før kunne man slet ikke sende imens.
    if (stream.state.status === 'working' || serverBusy) {
      setPendingAttachments([])
      followups.enqueue(text, attachmentIds, tilStreamFelter(chatCfg, kodeTilstand), attachmentBlocks)
      return
    }
    await sendNu(text, attachmentIds, undefined, attachmentBlocks, requireReceipt)
    if (readyAttachments.length) setPendingAttachments(prev => prev.filter(a => !readyAttachments.some(sent => sent.id === a.id)))
  }

  const sendNu = async (
    text: string,
    attachmentIds?: string[],
    controls?: FollowupItem['controls'],
    attachmentBlocks?: PersistedBlock[],
    requireReceipt = false,
  ) => {
    if (!config) throw new Error('Forbindelsen er ikke klar')
    const sessionId = sessions.activeId ?? (await opretSession()).id
    if (!sessions.activeId) void gemIndstillinger(sessionId, chatCfg)
    const cfg = controls ?? tilStreamFelter(chatCfg, kodeTilstand)
    if (requireReceipt) {
      await new Promise<void>((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('Kvittering mangler. Kontrollér samtalen før du prøver igen.')), 30000)
        stream.send(config, sessionId, text, { ...cfg, attachmentIds, attachmentBlocks,
          onAccepted: () => { clearTimeout(timer); resolve() },
          onRejected: error => { clearTimeout(timer); reject(error) },
        })
      })
    } else stream.send(config, sessionId, text, { ...cfg, attachmentIds, attachmentBlocks })
  }

  // Ref'en peger paa den NUVAERENDE sendNu, saa en widget sender med de valg
  // der gaelder nu — ikke dem der gjaldt da provideren blev monteret.
  sendNuRef.current = (t: string) => sendNu(t)

  // Skub en tekst ind i det KØRENDE run i stedet for at starte et nyt. Delt af
  // komponistens «Send nu» og af kortets svar: begge steder er teksten en
  // fortsættelse af et run der allerede kører — ikke en ny besked.
  const steerAktivtRun = async (tekst: string, key?: string) => {
    if (!config) throw new Error('Forbindelsen er ikke klar')
    const runId = stream.state.activeRunId || activeRunId
    if (!runId) throw new Error('Venter på run-id. Prøv igen om lidt.')
    await steerRun(config, runId, tekst, key)
  }

  const followups = useFollowupQueue({
    sessionId: sessions.activeId,
    busy: stream.state.status === 'working' || serverBusy,
    online: connectivity !== 'offline',
    send: (item) => sendNu(item.text, item.attachmentIds, item.controls, item.attachmentBlocks),
    steer: (item) => steerAktivtRun(item.text, item.steerKey),
  })

  // Et svar på et spørgsmål er ikke en NY besked — det er afslutningen på det
  // run der stillede spørgsmålet.
  //
  // Gik det gennem `ensureSessionAndSend`, blev det lagt i followup-KØEN,
  // fordi `busy` er sand netop mens runnet venter på svaret. Og køen tømmes
  // først når `busy` falder — men runnet venter på netop dét svar. Svaret
  // kunne derfor aldrig leveres (målt 16/10-2026 på Bjørns telefon: kortet
  // stod, knappen sagde «Sender…», og der skete ingenting).
  //
  // Den gamle test kunne ikke se fejlen: dens stream-status var `error`, altså
  // ikke-busy. Virkelighedens tilstand er `working` — runnet venter.
  //
  const answerPauseAsk = async (answer: string) => {
    if (!config) throw new Error('Forbindelsen er ikke klar')
    const busy = stream.state.status === 'working' || serverBusy
    if (busy) {
      await steerAktivtRun(answer, pendingPauseAsk?.toolId ? 'ask:' + pendingPauseAsk.toolId : undefined)
      return
    }
    await ensureSessionAndSend(answer)
  }

  const voice = useCompanionVoice({
    config, sessions, stream, mode: art, settings: chatCfg, create: opretSession,
    busy: arbejder || serverBusy || !!followups.items.length,
    blocked: changing || kodeLaast || !!pendingAttachments.length || !!followups.items.length,
    offline: connectivity !== 'connected',
    draft: tekst => { begin(); setIndsaet(p => ({ tekst, n: p.n + 1 })) },
  })
  const dictation = useComposerDictation(config, art)
  useEffect(() => () => stopReading(), [art, sessions.activeId, config])
  const startConversation = async () => {
    if (kodeLaast) return Alert.alert('Åbn en delt samtale i Code først')
    if (changing || arbejder || serverBusy || sessions.loading) return Alert.alert('Vent til samtalen er klar')
    if (pendingAttachments.length) return Alert.alert('Send eller fjern vedhæftningerne først')
    if (!config || connectivity === 'offline') return Alert.alert('Tale kræver forbindelse til Jarvis')
    await dictation.cancel()
    begin()
    voice.enter()
  }
  const dictationCancelRef = useRef(dictation.cancel)
  const dictationSessionRef = useRef(sessions.activeId)
  useEffect(() => { dictationCancelRef.current = dictation.cancel }, [dictation.cancel])

  useEffect(() => {
    if (!dictation.text) return
    setIndsaet(p => ({ tekst: dictation.text, n: p.n + 1 }))
    dictation.clearResult()
  }, [dictation.text, dictation.clearResult])

  useEffect(() => {
    if (String(appState).match(/inactive|background/)) void dictationCancelRef.current()
  }, [appState])

  useLayoutEffect(() => {
    if (dictationSessionRef.current !== sessions.activeId) {
      if (dictationSessionRef.current) {
        setPendingAttachments([])
        voice.exit()
      }
      dictationSessionRef.current = sessions.activeId
      void dictationCancelRef.current()
    }
  }, [sessions.activeId])

  // Upload billede (kamera/galleri) → stage som ventende vedhæftning i composeren
  // (BUG3: ikke auto-send). Sendes når brugeren trykker send, med valgfri besked.
  const stageAttachment = async (photo: CapturedPhoto) => {
    await stageAttachments([photo])
  }

  /**
   * Upload flere filer og læg dem i komponisten som ventende vedhæftninger.
   *
   * Hver fil uploades for sig, og en enkelt der fejler stopper ikke resten —
   * serveren kan afvise ÉN fil (malware, et arkiv der ikke kunne pakkes
   * sikkert ud) uden at de andre er noget i vejen med. Brugeren får at vide
   * hvilke der ikke kom med, i stedet for en samlet «det gik galt».
   */
  const draftTransfer = useRef<{ id: string; key: string } | null>(null)
  const pasteWorkspace = JSON.stringify([kodeTilstand ? 'code' : 'chat', ws.kind, ws.root])
  useEffect(() => {
    if (draftTransfer.current?.id !== sessions.activeId) draftTransfer.current = null
  }, [sessions.activeId])
  const stageAttachments = async (files: CapturedPhoto[]) => {
    if (!config || !files.length) return
    if (kodeLaast || changing) return Alert.alert('Vælg en samtale først')
    let sessionId: string
    try { sessionId = sessions.activeId ?? (await opretSession(id => {
      draftTransfer.current = { id, key: JSON.stringify([pasteWorkspace, '_new']) }
    })).id }
    catch { return Alert.alert('Kunne ikke oprette samtalen', 'Prøv at vedhæfte filen igen.') }
    const failed: string[] = []
    for (const f of files) {
      if (dictationSessionRef.current && dictationSessionRef.current !== sessionId) return
      const localId = `local-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
      setPendingAttachments((prev) => [
        ...prev,
        { id: localId, uri: f.uri, name: f.name, mime: f.mime, status: 'uploading', progress: 1 }
      ])
      try {
        const up = await uploadAttachment(config, sessionId, f, (progress) => {
          setPendingAttachments((prev) => prev.map((item) => (
            item.id === localId ? { ...item, progress, status: 'uploading' } : item
          )))
        })
        setPendingAttachments((prev) => prev.map((item) => (
          item.id === localId ? { ...item, uploadId: up.id, status: 'ready', progress: 100 } : item
        )))
      } catch (e) {
        setPendingAttachments((prev) => prev.map((item) => (
          item.id === localId ? { ...item, status: 'error', progress: 0 } : item
        )))
        failed.push(`${f.name}${describeUploadError(e)}`)
      }
    }
    if (failed.length) {
      Alert.alert(
        failed.length === 1 ? 'Filen kom ikke med' : 'Nogle filer kom ikke med',
        failed.join('\n')
      )
    }
  }

  const handleCapture = async (photo: CapturedPhoto) => {
    setCameraOpen(false)
    await stageAttachment(photo)
  }

  const handlePickGallery = async () => {
    setAttachMenuOpen(false)
    await stageAttachments(await pickImagesFromGallery())
  }

  const handlePickDocuments = async () => {
    setAttachMenuOpen(false)
    await stageAttachments(await pickDocuments())
  }

  useEffect(() => {
    const id = sessions.activeId
    if (!id) { setPins([]); return }
    let levende = true
    laesPins(id).then((p) => { if (levende) setPins(p) }).catch(() => undefined)
    return () => { levende = false }
  }, [sessions.activeId])

  const handleTogglePin = (messageId: string) => {
    const id = sessions.activeId
    if (!id) return
    void haptik('markér')
    skiftPin(id, messageId).then(setPins).catch(() => undefined)
  }

  const handleSaveMemory = (message: { id?: string; content: string }) => {
    if (!config) return
    void haptik('markér')
    gemSomHukommelse(
      config, message.content, sessions.activeId ?? undefined, message.id ? String(message.id) : undefined
    ).then((r) => {
      // Kvitteringen er hele pointen: uden den ved man ikke om han fik den.
      Alert.alert(r.ok ? 'Husket' : 'Ikke gemt', r.besked)
    })
  }

  // Deling udefra: Android har haft filtrene siden 0.2.16, men INGEN har
  // læst dem — en dør uden nogen bag. Nu lander det delte i komposeren.
  // Det sendes IKKE af sig selv: man skal kunne skrive hvad der skal ske
  // med det, før han går i gang.
  useEffect(() => {
    const modtag = (intent: DeltIntent) => {
      if (!kanModtage(intent.mimeType)) {
        Alert.alert('Kan ikke tage imod', 'Jarvis kan tage imod tekst, billeder og PDF.')
        return
      }
      const h = tolkDeling(intent)
      if (h.slags === 'ingenting') return
      begin()
      if (h.slags === 'filer') {
        void stageAttachments(
          h.uris.map((uri, i) => ({ uri, name: `delt-${i + 1}`, mime: intent.mimeType || 'application/octet-stream' }))
        )
      }
      if (h.udkast) setIndsaet((p) => ({ tekst: h.udkast, n: p.n + 1 }))
    }
    void deling.vedOpstart().then((i) => { if (i) modtag(i) })
    return deling.lyt(modtag)
  }, [])

  // Kaldes når vedhæft-fladen åbnes: to billige opslag, ikke en poll.
  const opdaterKontekst = () => {
    loadPrecision().then(setCtxPraecision).catch(() => undefined)
    getOrCreateDeviceIdentity().then((d) => setEnhedsNavn(d.deviceName)).catch(() => undefined)
    Clipboard.hasStringAsync().then(setCtxUdklip).catch(() => setCtxUdklip(false))
  }

  const handleKontekst = async (slags: KontekstSlags) => {
    void haptik('markér')
    if (slags === 'kamera') { setAttachMenuOpen(false); setCameraOpen(true); return }
    if (slags === 'fil') { await handlePickDocuments(); return }
    if (slags === 'udklip') {
      const t = await Clipboard.getStringAsync().catch(() => '')
      if (t.trim()) { setAttachMenuOpen(false); setIndsaet((p) => ({ tekst: t, n: p.n + 1 })) }
      return
    }
    if (slags === 'enhed') {
      setAttachMenuOpen(false)
      setIndsaet((p) => ({ tekst: `Jeg skriver fra ${enhedsNavn || 'denne enhed'}.`, n: p.n + 1 }))
      return
    }
    // Lokation: hentes FØRST når man beder om den, og med den præcision
    // Bjørn har valgt i indstillinger — ikke den bedste enheden kan give.
    const precision = await loadPrecision().catch(() => 'off' as const)
    const pos = await getDeviceLocation(precision).catch(() => null)
    setAttachMenuOpen(false)
    if (!pos) { Alert.alert('Ingen lokation', `Kunne ikke hente en position (${precisionLabel(precision)}).`); return }
    setIndsaet((p) => ({ tekst: `Jeg er her: ${pos.label}`, n: p.n + 1 }))
  }

  const handleNewSession = () => {
    begin()
    setPanelOpen(false)
    if (pendingAttachments.length) return Alert.alert('Send eller fjern vedhæftningerne først')
    if (kodeTilstand && enhedsRegelLukker) return
    if (config) opretSession().catch(() => Alert.alert('Kunne ikke oprette samtalen'))
  }

  const lastUserMessage = useMemo(() => {
    for (let i = sessions.messages.length - 1; i >= 0; i--) {
      if (sessions.messages[i]?.role === 'user') return sessions.messages[i]
    }
  }, [sessions.messages])
  const canRetry =
    !!lastUserMessage && (stream.state.status === 'interrupted' || stream.state.status === 'error')
  // Er der overhovedet et kort at gøre plads til? Afgør om afstandsklodsen
  // nedenfor findes — en klods uden noget at holde afstand fra er bare et hul.
  // Banneret taeller med: det ligger i samme blok som kortene, og uden det
  // ville det mangle den afstandsklods der holder det over komposeren.
  const levendeBlokke = useMemo(() => visibleStreamBlocks(stream.state),
    [stream.state.blocks, stream.state.provisionalText, stream.state.provisionalBlockIndex])
  const pendingPauseAsk = useMemo(() => activePauseAsk(
    sessions.messages,
    stream.state.status === 'working' ? levendeBlokke : [],
    stream.state.status === 'working' ? stream.state.activeRunId ?? undefined : serverBusy ? activeRunId : undefined,
  ), [sessions.messages, levendeBlokke, stream.state.status, stream.state.activeRunId, serverBusy, activeRunId])
  // Render-ACK-attribution skal bruge blokkens OPRINDELIGE strømindeks.
  // `withoutPauseAsk` nedenfor fjerner pause-blokken fra visningslisten, så
  // positionen i den filtrerede liste peger på naboblokkens tilbud (mount
  // af B kvitterer A). Stempl indekset på FØR filtrering, så det følger
  // blokken gennem listen til fladens identitet.
  const annoteredeBlokke = useMemo(
    () => medOprindeligtIndeks(levendeBlokke),
    [levendeBlokke],
  )
  const visibleBlocks = useMemo(() => erLevendeAfloest(sessions.messages, stream.state.status) ? [] : (withoutPauseAsk(annoteredeBlokke) ?? []),
    [sessions.messages, stream.state.status, annoteredeBlokke])
  // 22/12-2026: En tool-godkendelse blokerer den stream den kom fra — kun dens
  // egen samtale maa tegne kortet (samme regel som desk's GodkendelsesKort).
  // `opsamlVentende` samler stadig ejerens kort paa tvaers af samtaler, saa det
  // staar klar i det oejeblik han aabner samtalen — men det lander ikke laengere
  // i en fremmed samtale. Mangler `sessionId` (aeldre event uden feltet), vises
  // kortet som hidtil.
  const synligApproval =
    stream.approval && config && (!stream.approval.sessionId || stream.approval.sessionId === sessions.activeId)
      ? stream.approval
      : null
  const partial = sessions.activeSession?.history_truncated ? sessions.activeId : null
  const onLoadHistory = config && partial ? async () => {
    await sessions.select(config, partial, true, 'code', true)
  } : undefined
  const startside = !!companion && home
  const hasCard = canRetry || Boolean(synligApproval) || Boolean(genoptagelse?.message) || Boolean(pendingPauseAsk)

  return (
    <View style={styles.root}>
      {!startside && <>
      {!companion && <OfflineNotice connectivity={connectivity} reconnecting={stream.reconnecting} outboxCount={outboxCount} />}
      {sessions.sessionLoadError && !(companion && kodeTilstand) ? <Text accessibilityRole="alert">{sessions.sessionLoadError}</Text> : null}
      </>}
      <View style={styles.flex}>
        {/* Svæver ligesom TopBar og komponisten. Som almindeligt søskende-
            element ville feltet lande i y=0 — altså BAG den svævende
            topbjælke, hvor man hverken kan se eller ramme det.
            insets.top + 52 = under bjælken; tråden ruller videre bagved. */}
        <View style={[styles.floatSearch, { top: companion ? 64 : insets.top + 52 }]} pointerEvents="box-none">
        <ChatSearchBar key={sessions.activeId} onLoadHistory={onLoadHistory}
          visible={!startside && soegAaben}
          messages={sessions.messages}
          onJump={(id) => listRef.current?.jumpToMessage(id)}
          onClose={() => setSoegAaben(false)}
        />
        </View>
        <CompanionFrame audioBusy={voice.state === 'speaking' || !['idle','error'].includes(dictation.state)}
          nav={companion && { ...companion, remoteOnly: remote.remoteOnly, browser: isOwner ? companion.browser : undefined }} context={kontekst} state={{...shell,back}} name={displayName} code={kodeTilstand}
          loading={changing || (sessions.loading && !sessions.activeId)}
          pending={kodeLaast || changing || sessions.loading || !!sessions.sessionLoadError || hasCard || stream.state.blocks.length > 0}
          bottom={composerHeight + liftPadding} busy={stream.state.status === 'working' || serverBusy}
          hasSession={!!sessions.activeId} canStart={!(kodeTilstand && enhedsRegelLukker) && !changing && !pendingAttachments.length && !sessions.loading}
          subject={synligApproval ? 'Afventer din godkendelse' : pendingPauseAsk ? 'Jarvis venter på dit svar' :
            canRetry ? 'Svar afbrudt · åbn for at prøve igen' : sessions.sessions?.find(s => s.id === sessions.activeId)?.title}
          messages={sessions.messages} posts={notifikationer} error={notifFejl}
          mode={toCode=>{
            if (pendingAttachments.length) {
              Alert.alert('Vedhæftninger i kladden', 'Send eller fjern dem, før du skifter mellem Chat og Code.')
              return
            }
            onSkiftFlade?.(toCode)
          }} draft={tekst=>setIndsaet(p=>({tekst,n:p.n+1}))}
          action={key=>({
            menu:()=>setPanelOpen(true), newChat:()=>{ routed.current=true; sessions.newChat() }, settings:()=>openRoute('settings'), search:()=>{begin();setSoegAaben(true)},
            conversation:()=>setChatCfgOpen(true), model:()=>setModelPickerOpen(true),
            permissions:()=>setPermissionPickerOpen(true), workspace:()=>setWsAaben(true),
            gallery:()=>void handlePickGallery(), files:()=>void handlePickDocuments(),
            extras:()=>{opdaterKontekst();setAttachMenuOpen(true)},
            call:()=>void startConversation(),
            activity:()=>{if(notifFejl)hentNotifikationerNu();openRoute('activity')},
            kamera:()=>setCameraOpen(true), lokation:()=>void handleKontekst('lokation'),
            mikrofon:()=>{voice.exit();void dictation.start()}, push:()=>companion?.push(),
          })[key]()}>
        <View style={{ flex: 1, marginTop: companion ? 34 : 0, overflow: 'hidden' }}>
          {companion && kodeTilstand && !changing && (!sessions.loading || sessions.activeId) && (
            <RemoteCodeBar rows={sessions.sessions ?? []} id={sessions.activeId} failed={remote.failed}
              revoked={!!sessions.sessionLoadError} refresh={remote.refresh} select={handleSelectSession} />
          )}
          {!companion && showGreeting ? (
            <GreetingHero userName={displayName} presence={presence} />
          ) : (
            <WidgetPrompt.Provider value={widgetPrompt}>
            <MessageList onLoadHistory={onLoadHistory}
              ref={listRef}
              sessionId={sessions.activeId}
              presentation={art}
              runId={stream.state.activeRunId}
              outputTokens={stream.state.usage.output}
              topInset={companion ? 10 : topInset}
              messages={sessions.messages}
              blocks={visibleBlocks}
              // Liveness-værnet (spejlet fra desk 3/10-2026, `8b054042f`):
              // serverens «kører»-svar dækker også runnets EFTERSLÆB —
              // `/active-runs` melder først færdig når `mark_done` er kørt til
              // sidst i runnets `finally`. Er det run serveren rapporterer vores
              // EGET (samme id som streamen kører under), er der intet fremmed
              // at vente på, og linjen skal ikke holdes oppe af det. Er id'et
              // tomt, falder vi tilbage til «vis» — som desk's `!currentRun?.run_id`.
              working={
                stream.state.status === 'working'
                || (serverBusy && !(activeRunId && activeRunId === stream.state.activeRunId))
              }
              finalAnswerStarted={stream.state.finalAnswerStarted}
              arbejdslinje={arbejdslinjeTekst(stream.state.workingStep, stream.state.workingAction)}
              // Turens ur findes KUN mens turen kører (Bjørn 11/10-2026: «tid
              // skal kun vises i den aktuelle linje, ikk i de færdige»).
              //
              // `working` dur IKKE som vagt her, hvor nærliggende den end er:
              // den tænder også på serverens EFTERSLÆB (`serverBusy`), så i
              // vinduet mellem `message_stop` og runnets `mark_done` stod uret
              // på en linje hvor alt arbejde var færdigt — og tikkede videre.
              // Målt 11/10: med én `done`-blok og `working` tegnes BÅDE linjen
              // og uret. `status` er det skarpe signal — den er 'working' kun
              // mens turen kører, uanset om det enkelte kald er færdigt.
              turStart={stream.state.status === 'working' ? stream.state.turStart : null}
              // Rundens overskrift — «Rettede fejl i login». Uden den her linje
              // ville etiketten blive regnet, sendt og gemt i tilstanden uden
              // nogensinde at naa skaermen: husets hyppigste fejl.
              rundeEtiketter={stream.state.rundeEtiketter}
              skillFlade={stream.state.skillFlade}
              nyeFra={nyeFra}
              onRewind={stream.state.status === 'working' || serverBusy ? undefined : (id) => void spolTilbageHertil(id)}
              visning={visning}
              tankeResumeer={stream.state.tankeResumeer}
              onResend={(text) => void ensureSessionAndSend(text)}
              pins={pins}
              onTogglePin={sessions.activeId ? handleTogglePin : undefined}
              onSaveMemory={config ? handleSaveMemory : undefined}
              onScrollOffset={onScrollOffset}
              bottomInset={composerBottomInset(liftPadding, composerHeight)}
            />
            </WidgetPrompt.Provider>
          )}
        </View>
        </CompanionFrame>
        {!startside && !showGreeting ? (
          <ScrollToBottom
            visible={scrolledUp && !composerFocused && sessions.messages.length >= 2}
            bottom={composerBottomInset(liftPadding, composerHeight) + 84}
            onPress={jumpToBottom}
            live={stream.state.status === 'working' || serverBusy}
          />
        ) : null}
        {/* Kortene skal stå OVER den svævende komponist, ikke bag den.
            Men KUN når der faktisk er et kort. Første udgave gav indpakningen
            bundmargen ubetinget, og så åd en tom kasse pladsen mellem tråden og
            komponisten — og med tastaturet fremme voksede marginen med
            tastaturets højde og skubbede hele tråden ud af skærmen.
            En afstandsklods skal kun findes, når der er noget at holde afstand
            fra. */}
        {!startside && <View
          style={cardSpacerStyle(hasCard, composerHeight, liftPadding)}
          pointerEvents="box-none"
        >
        {/* Oeverst i blokken: varslet hoerer over komposeren, sammen med
            fejl- og godkendelses-kortene — ikke i toppen af skaermen. */}
        <GenoptagelsesBanner varsel={genoptagelse} onLuk={() => setGenoptagelse(null)} />
        {canRetry ? (
          stream.streamError && stream.streamError.kind ? (
            // Kanonisk fejl (Canonical Error System, Fase 2): rigt kort med titel,
            // hvad-systemet-gjorde og fix_hint.
            <ErrorCard
              error={stream.streamError}
              onRetry={
                stream.streamError.retryable
                  ? () => {
                      stream.clearError()
                      void ensureSessionAndSend(lastUserMessage.content)
                    }
                  : undefined
              }
              onDismiss={() => stream.clearError()}
            />
          ) : (
            <ErrorBanner
              title={
                stream.streamError
                  ? stream.streamError.message
                  : stream.state.status === 'interrupted'
                    ? 'Svar stoppet'
                    : 'Stream fejlede'
              }
              detail={
                stream.streamError?.fixHint
                  ? stream.streamError.fixHint
                  : 'Du kan prøve den seneste besked igen.'
              }
              actionLabel={!stream.streamError || stream.streamError.retryable ? 'Prøv igen' : undefined}
              onAction={
                !stream.streamError || stream.streamError.retryable
                  ? () => {
                      stream.clearError()
                      void ensureSessionAndSend(lastUserMessage.content)
                    }
                  : undefined
              }
              onDismiss={stream.streamError ? () => stream.clearError() : undefined}
            />
          )
        ) : null}
        {synligApproval && config ? (
          <ApprovalCard
            approval={synligApproval}
            onApprove={() => void stream.approve(config)}
            onDeny={() => void stream.deny(config)}
          />
        ) : null}
        {pendingPauseAsk ? (
          <PauseAndAskCard
            key={JSON.stringify([sessions.activeId, pendingPauseAsk.toolId ?? pendingPauseAsk.question])}
            ask={pendingPauseAsk}
            onAnswer={answerPauseAsk}
          />
        ) : null}
        </View>}
        {/* Komponisten SVÆVER: tråden ruller bag den, som i ChatGPT-appen.
            Den løftes selv af tastaturet (bottom: liftPadding) frem for at
            containeren skubbes — ellers ville listen blive kortere og
            rulle-positionen hoppe hver gang tastaturet kom frem. */}
        <View
          style={[styles.floatBottom, { bottom: liftPadding }]}
          pointerEvents="box-none"
          onLayout={(e) => {
            const h = Math.round(e.nativeEvent.layout.height)
            setComposerHeight((prev) => (Math.abs(prev - h) > 1 ? h : prev))
          }}
        >
        {!companion && <KantFade retning="op" navn="komponist"
          over={composerFocused ? 0 : 56} under={composerFocused ? 32 : 0} />}
        <View style={[styles.komponistIndhold,companion && {paddingBottom:0,backgroundColor:tokens.color.bg0}]} pointerEvents="box-none">
        {!startside && <>
        <ResearchStatus research={stream.state.research} />
        <KodeLaastBanner vis={!companion && kodeLaast && !changing && !sessions.loading} />
        <TilbagespolBanner
          fjernet={tilbagespolet?.fjernet ?? null}
          fejl={spolFejl}
          onFortryd={() => void fortrydSpol()}
          onLuk={() => { setTilbagespolet(null); setSpolFejl('') }}
        />
        <KoeChip
          items={followups.items}
          busy={stream.state.status === 'working' || serverBusy}
          canSteer={!!(stream.state.activeRunId || activeRunId)}
          error={followups.error}
          onEdit={followups.edit}
          onRemove={followups.remove}
          onMove={followups.move}
          onSendNow={(id) => { void followups.sendNow(id) }}
        />
        </>}
        <Composer
          companion={companion ? {home,code:kodeTilstand,begin,access:()=>shell.show('access'),
            status:({awake:'vågen',working:'arbejder',quiet:'stille',unknown:'ukendt'})[presence.state],
            online:presence.state!=='unknown', network:{connectivity,reconnecting:!!stream.reconnecting,outboxCount}} : undefined}
        config={config}
          sessionId={sessions.activeId}
          pasteWorkspace={pasteWorkspace}
          fromNewDraft={draftTransfer.current?.id === sessions.activeId ? draftTransfer.current?.key : undefined}
          pasteSendReady={connectivity !== 'offline' && !arbejder && !serverBusy}
          indsaet={indsaet}
          disabled={!config || changing || sessions.loading || kodeLaast || pendingAttachments.some((a) => a.status === 'uploading')}
          working={stream.state.status === 'working' || serverBusy}
          modelLabel={chatCfg.model?.label ?? modelChoices[0]?.label}
          onSend={ensureSessionAndSend}
          onStop={() => {
            if (!config) return
            // Streamer vi selv → stop lokalt; ellers afbryd serverens run for
            // sessionen (fx et run der fortsatte mens appen var i baggrunden).
            if (stream.state.status === 'working') {
              void stream.stop(config)
            } else if (serverBusy && sessions.activeId) {
              void cancelActiveRun(config, sessions.activeId).catch(() => undefined)
            }
          }}
          onPressModel={() => setModelPickerOpen(true)}
          onAttach={companion ? ()=>shell.show('plus') : () => { opdaterKontekst(); setAttachMenuOpen(true) }}
          onDictate={companion ? ()=>void shell.access('mikrofon',()=>{voice.exit();void dictation.start()}) : () => {
            voice.exit()
            void dictation.start()
          }}
          onConversation={() => void startConversation()}
          dictationState={dictation.state}
          dictationElapsedMs={dictation.elapsedMs}
          dictationError={dictation.error}
          dictationLevel={dictation.level}
          onStopDictation={() => { void dictation.stop() }}
          onCancelDictation={() => { void dictation.cancel() }}
          attachments={pendingAttachments}
          onRemoveAttachment={(id) =>
            setPendingAttachments((prev) => prev.filter((a) => a.id !== id))
          }
          onFocusChange={setComposerFocused}
          showJumpToBottom={!startside && scrolledUp && composerFocused}
          onJumpToBottom={jumpToBottom}
          thinkingMode={chatCfg.thinkingMode}
          permission={chatCfg.spoergFoerst ? 'ask' : 'trust'}
          // KUN i code-fladen. Komponisten har allerede kontrakten «ingen
          // handler = ingen knap», saa porten hoerer hjemme her frem for som
          // et ekstra flag ned gennem komponenten.
          //
          // Tilladelser handler om hvad Jarvis maa goere ved filer og skal —
          // et valg der kun giver mening naar man arbejder. I en samtale er
          // skjoldet et ikon man aldrig roerer, paa den plads hvor de faa
          // knapper man BRUGER skal staa.
          onPressPermission={kodeTilstand && !remote.remoteOnly ? () => setPermissionPickerOpen(true) : undefined}
        />
        </View>
        </View>
      </View>

      <ModelPicker
        open={modelPickerOpen}
        bottomOffset={liftPadding + Math.max(68, composerHeight - 12)}
        choices={modelChoices}
        selectedLabel={chatCfg.model?.label ?? modelChoices[0]?.label}
        thinkingMode={chatCfg.thinkingMode}
        onThinkingModeChange={(thinkingMode) => {
          const sid = sessions.activeId
          const next = { thinkingMode }
          setChatCfg((current) => ({ ...current, ...next }))
          if (sid) void gemIndstillinger(sid, next).then(setChatCfg).catch(() => undefined)
        }}
        onSelect={(m) => {
          const sid = sessions.activeId
          const model = m.model ? m : null
          setChatCfg((current) => ({ ...current, model }))
          if (sid) void gemIndstillinger(sid, { model }).then(setChatCfg).catch(() => undefined)
        }}
        onClose={() => setModelPickerOpen(false)}
      />

      <PermissionPicker
        open={permissionPickerOpen && !remote.remoteOnly}
        selected={chatCfg.spoergFoerst ? 'ask' : 'trust'}
        onSelect={(mode: ApprovalMode) => {
          const next = { spoergFoerst: mode === 'ask' }
          const sid = sessions.activeId
          setChatCfg((current) => ({ ...current, ...next }))
          if (sid) {
            void gemIndstillinger(sid, next).then(setChatCfg).catch(() => undefined)
            // Skriv til serveren så desk — og telefonens andre samtaler — arver
            // valget. Fejler det, står valget stadig lokalt, og næste
            // samtale-åbning forsøger igen.
            if (config) void saetSessionPermission(config, sid, mode).catch(() => undefined)
          }
        }}
        onClose={() => setPermissionPickerOpen(false)}
      />

      {config ? (
        <SidePanel
          open={panelOpen}
          onClose={() => setPanelOpen(false)}
          displayName={displayName}
          config={config}
          kodeTilstand={kodeTilstand}
          // Tælleren på «Aktivitet»-feltet. Samme regel som desk's klokke: en
          // fejlet hentning nulstiller IKKE tallet — `notifikationer` rører
          // ikke ved en fejl (kun `notifFejl` sættes), så badgen viser sidste
          // kendte antal frem for at springe til 0 og lyve om at alt er klart.
          activityAntal={notifikationer?.length ?? 0}
          // Den synlige markør, uafhængig af tallet ovenfor — ellers kunne
          // «3» stå på feltet mens hentningen reelt fejler, uden noget der
          // sagde det før man trykkede ind. Samme hul som desk lukkede med
          // `.klokke-fejl` i Klokke.tsx.
          activityFejl={notifFejl}
          onSkiftFlade={onSkiftFlade
            ? (tilKode) => {
              if (pendingAttachments.length) return Alert.alert('Send eller fjern vedhæftningerne først')
              begin(); onSkiftFlade(tilKode); setPanelOpen(false)
            }
            : undefined}
          sessions={sessions.sessions}
          activeId={sessions.activeId}
          onSelectSession={handleSelectSession}
          onNewSession={kodeTilstand && enhedsRegelLukker ? undefined : handleNewSession}
          workingIds={activeRunIds}
          unreadIds={unreadIds}
          onSessionAction={(h) => {
            if (!config) return
            // Handlingen udfoeres OG listen hentes igen. Uden opfriskningen
            // ville en fastgjort samtale blive staaende hvor den var, og en
            // slettet blive staaende helt — serveren er den der bestemmer
            // raekkefoelgen, ikke klienten.
            const efter = () => { void sessions.refresh(config, art).catch(() => Alert.alert('Kunne ikke opdatere listen')) }
            if (h.slags === 'rename' && h.titel) {
              void renameSession(config, h.id, h.titel).then(efter).catch(() => Alert.alert('Kunne ikke omdøbe samtalen'))
            } else if (h.slags === 'delete') {
              if (sessions.activeId === h.id && pendingAttachments.length) return Alert.alert('Send eller fjern vedhæftningerne først')
              void deleteSession(config, h.id).then(() => {
                // Slettede man den man stod i, skal skaermen ikke blive ved med
                // at vise en samtale der ikke findes.
                if (sessions.activeId === h.id) sessions.newChat()
                efter()
              }).catch(() => Alert.alert('Kunne ikke slette samtalen'))
            } else if (h.slags === 'flags' && h.flags) {
              void setSessionFlags(config, h.id, h.flags).then(efter).catch(() => Alert.alert('Kunne ikke ændre samtalen'))
            }
          }}
          isOwner={inHousehold}
          onOpenSenses={() => {
            setPanelOpen(false)
            openRoute('senses')
          }}
          onOpenArtifacts={() => {
            setPanelOpen(false)
            openRoute('artifacts')
          }}
          onOpenBilleder={() => {
            setPanelOpen(false)
            openRoute('images')
          }}
          onOpenActivity={() => {
            setPanelOpen(false)
            openRoute('activity')
          }}
          onOpenSettings={() => {
            setPanelOpen(false)
            openRoute('settings')
          }}
          onOpenChatSettings={sessions.activeId ? () => {
            setPanelOpen(false)
            setChatCfgOpen(true)
          } : undefined}
          bubbleSupported={bubbleSupported}
          onFloatActive={() => {
            const id = sessions.activeId
            if (!id) return
            const title = (sessions.sessions ?? []).find((s) => s.id === id)?.title || 'Jarvis'
            bubble.floatCurrentChat(id, title)
          }}
        />
      ) : null}

      <ChatSettingsSheet
        visible={chatCfgOpen}
        onSearch={() => { begin();setSoegAaben(true) }}
        cfg={chatCfg}
        kodeFlade={kodeTilstand}
        remoteOnly={remote.remoteOnly}
        modeller={modelChoices.filter((c) => c.model)}
        onChange={(next) => {
          const sid = sessions.activeId
          if (!sid) return
          if (config && next.spoergFoerst !== undefined && !remote.remoteOnly) {
            void saetSessionPermission(config, sid, next.spoergFoerst ? 'ask' : 'trust')
              .catch(() => Alert.alert('Kunne ikke ændre tilladelserne i Desk'))
          }
          // Optimistisk: kontakten skal føles øjeblikkelig, og et fejlet skriv
          // må ikke rulle UI'et tilbage midt under fingeren.
          setChatCfg((nu) => ({ ...nu, ...next }))
          void gemIndstillinger(sid, next).then(setChatCfg).catch(() => undefined)
        }}
        onClose={() => setChatCfgOpen(false)}
      />

      <Modal visible={isRouteOpen('settings')} animationType="slide" onRequestClose={closeTopRoute}>
        <SettingsScreen onClose={closeTopRoute} />
      </Modal>

      <AttachMenu
        visible={attachMenuOpen}
        bottomOffset={liftPadding + Math.max(68, composerHeight - 12)}
        researchMode={chatCfg.researchMode === 'on'}
        onResearchModeChange={(enabled) => {
          const next = { researchMode: enabled ? 'on' as const : 'off' as const }
          const sid = sessions.activeId
          setChatCfg((current) => ({ ...current, ...next }))
          if (sid) void gemIndstillinger(sid, next).then(setChatCfg).catch(() => undefined)
        }}
        kontekster={byggeKontekster({
          kameraTilladt: true,
          lokationsPraecision: ctxPraecision,
          sidsteFil: pendingAttachments[pendingAttachments.length - 1]?.name,
          udklipHarTekst: ctxUdklip,
          enhedsNavn: enhedsNavn || undefined
        })}
        onKontekst={(slags) => void handleKontekst(slags)}
        onCamera={() => {
          setAttachMenuOpen(false)
          setCameraOpen(true)
        }}
        onGallery={() => void handlePickGallery()}
        onUpload={() => void handlePickDocuments()}
        onPick={(photos) => {
          setAttachMenuOpen(false)
          void stageAttachments(photos)
        }}
        onClose={() => setAttachMenuOpen(false)}
      />

      <Modal visible={isRouteOpen('senses')} animationType="slide" onRequestClose={closeTopRoute}>
        <SensesScreen onClose={closeTopRoute} />
      </Modal>

      <Modal visible={isRouteOpen('artifacts')} animationType="slide" onRequestClose={closeTopRoute}>
        {/* Mappen er den code står i — samme som desk' artefakt-menu. Et tryk
            på en fil åbner samtalen hvor den sidst blev rørt. */}
        <ArtifactsScreen
          onClose={closeTopRoute}
          root={ws.root}
          onOpenSession={(sid) => { closeTopRoute(); handleSelectSession(sid) }}
        />
      </Modal>

      {config ? (
        <WorkspacePicker
          aaben={wsAaben && !remote.remoteOnly}
          onClose={() => setWsAaben(false)}
          config={config}
          nuvaerende={ws}
          onVaelg={(kind, root) => {
            // Saet lokalt FOERST, saa headeren svarer med det samme. Serveren
            // er stadig sandheden - men et valg der venter paa et rundtur
            // foeles som om trykket ikke virkede.
            setWs({ kind, root })
            if (sessions.activeId) {
              void saetSessionWorkspace(config, sessions.activeId, kind, root)
                .catch(() => undefined)
            }
          }}
        />
      ) : null}

      <Modal visible={isRouteOpen('images')} animationType="slide" onRequestClose={closeTopRoute}>
        <BillederScreen
          sessionId={sessions.activeId ?? ''}
          onClose={closeTopRoute}
        />
      </Modal>

      <Modal visible={isRouteOpen('activity')} animationType="slide" onRequestClose={closeTopRoute}>
        <ActivityCenterScreen
          onClose={closeTopRoute}
          runs={activityRuns}
          outboxCount={outboxCount}
          presenceSummary={presence.state}
          notifikationer={notifikationer}
          notifFejl={notifFejl}
          onAfgoer={afgoerNotif}
          onGenhent={() => { hentNotifikationerNu(); setActivityReload(n => n + 1) }}
          onAabn={aabnNotif}
        />
      </Modal>

      <Modal visible={cameraOpen} animationType="slide" onRequestClose={() => setCameraOpen(false)}>
        <CameraCapture onCapture={handleCapture} onClose={() => setCameraOpen(false)} />
      </Modal>

      <VoiceOverlay
        active={voice.active} live={voice.live}
        state={voice.state}
        lastProvider={voice.lastProvider} lastTranscriber={voice.lastTranscriber} code={kodeTilstand}
        level={voice.level}
        problem={voice.problem}
        interrupt={voice.interrupt}
        workingStep={stream.ejerSession === sessions.activeId ? stream.state.workingStep : null}
        background={stream.ejerSession === sessions.activeId && stream.state.status === 'working' &&
          (!!stream.state.workingStep || stream.state.blocks.some(b => b?.type === 'tool_use'))}
        approval={synligApproval}
        onApprove={config ? () => void stream.approve(config) : undefined}
        onDeny={config ? () => void stream.deny(config) : undefined}
        startListening={voice.startListening}
        stopListening={voice.stopListening}
        exit={voice.exit}
        onCameraContext={() => {
          if (!voice.live) voice.exit()
          setCameraOpen(true)
        }}
      />
    </View>
  )
}
