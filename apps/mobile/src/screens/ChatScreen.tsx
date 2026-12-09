import { useCallback, useEffect, useRef, useState } from 'react'
import { Alert, Animated, AppState, BackHandler, Linking, Modal, Pressable, StyleSheet, Text, View } from 'react-native'
import notifee, { EventType } from '@notifee/react-native'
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
import { PauseAndAskCard } from '../components/PauseAndAskCard'
import { useVoiceConversation } from '../lib/useVoiceConversation'
import { useComposerDictation } from '../lib/useComposerDictation'
import { VoiceOverlay } from '../components/VoiceOverlay'
import type { ContentBlock } from '../lib/sseProtocol'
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
import { hentGenoptagelsesVarsel } from '../lib/apiClient'
import { skalSpoergeOmVarsel } from '../lib/genoptagelsesVarsel'
import { KodeLaastBanner } from '../components/KodeLaastBanner'
import { useNyeBeskeder } from '../lib/useNyeBeskeder'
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
import { fetchPresence, type Presence } from '../lib/companionClient'
import { livesInHousehold } from '../lib/household'
import { SensesScreen } from './SensesScreen'
import { ArtifactsScreen } from './ArtifactsScreen'
import { BillederScreen } from './BillederScreen'
import { WorkspacePicker } from '../components/WorkspacePicker'
import { JobsPanel } from '../components/JobsPanel'
import { saetSessionWorkspace } from '../lib/workspaceApi'
import { ActivityCenterScreen } from './ActivityCenterScreen'
import { cancelActiveRun, cancelRunById, compactNow, deleteSession, denyTool, getActiveRunSnapshot, getContextUsage, getGitStatus, getActiveRuns, getModelOptions, renameSession, setSessionFlags, steerRun, uploadAttachment, whoami, type ContextUsage, type GitStatus, spolTilbage, fortrydTilbagespoling, hentKodeAdgang, hentNotifikationer, afgoerNotifikation, setNotifikation, type Notifikation } from '../lib/apiClient'
import { computeUnread } from '../lib/sessionStatus'
import { loadLastSeen, markSeen } from '../lib/lastSeen'
import { loadLastSession, saveLastSession } from '../lib/sessionStore'
import { bubble } from '../lib/bubbleModule'
import {
  clearRunInProgressNotification,
  handleNotificationAction,
  submitNotificationReply
} from '../lib/push'
import { computeRuntimePolicy } from '../lib/mobileRuntimePolicy'
import { loadBatterySaver } from '../lib/batteryPrefs'
import { enqueueOutboxItem, loadOutbox, removeOutboxItem, markOutboxFailed } from '../lib/offlineOutbox'
import { intentFromPushData, intentFromUrl, type MobileIntent } from '../lib/deepLink'
import { popRoute, pushRoute, topRoute, type MobileRoute, type MobileRouteName } from '../lib/mobileRoutes'
import { useAuth } from '../state/AuthContext'
import { useSessions } from '../state/SessionContext'
import { useStream } from '../state/StreamContext'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { LiveSamtale } from '../components/LiveSamtale'
import { useFladeLogSender } from '../lib/fladeLog'

// Rolle-bevidst model-valg (spejler desktop-composeren):
// member er LÅST til Standard/Pro (= ollama deepseek flash/pro, mappes
// server-side); owner får hele paletten fra /chat/visible-providers.
const MEMBER_CHOICES: ModelChoice[] = [
  { model: 'standard', providerChoice: '', label: 'Standard' },
  { model: 'pro', providerChoice: '', label: 'Pro' }
]
// Tom model = «serverens egen standard». Den er `visible_model_name`, maalt
// 28/9-2026 til 'deepseek-v4-flash' — og kort-navnet for den er «V4 Flash».
// Stod der «Deepseek» (provideren), fyldte det mere end modellen selv.
const OWNER_DEFAULT: ModelChoice = { model: '', providerChoice: 'deepseek', label: 'V4 Flash' }

interface ChatScreenProps {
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
  /** Stiger når «Baggrundsjobs» vælges i tre-prik menuen. */
  jobsSignal?: number
  /** Headerens samlede højde (`insets.top + headerHeight`) — se MessageList. */
  topInset?: number
  /** Samtalens visning meldes op til topbjælkens menu. */
  onVisning?: (v: Visning) => void
  /** Menuens valg — et ønske med løbenummer, så samme valg to gange også virker. */
  visningOenske?: { v: Visning; n: number } | null
}

export function ChatScreen({
  openPanelSignal = 0, syncSignal = 0, onSyncDone, onKontekst, compactSignal = 0,
  kodeTilstand = false, onSkiftFlade, onKodeKontekst, workspaceSignal = 0, jobsSignal = 0, onVisning, visningOenske, topInset = 0,
}: ChatScreenProps) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { config } = useAuth()
  const sessions = useSessions()
  const stream = useStream()
  useFladeLogSender(config, stream.state.activeRunId)

  // ── Varslet om arbejde der aldrig blev faerdigt ────────────────────────
  // Her, i ChatScreen, fordi App holder BEGGE skaerme monteret (skjult, ikke
  // unmountet) — saa effekten koerer uanset om han staar paa Snak eller
  // Arbejde. I desk laa den tilsvarende inde i en komponent der KUN var
  // monteret paa én flade, og fire rettelser gik til noget der ikke var paa
  // skaermen. Her er antagelsen pinnet i en test.
  //
  // HVORNAAR der spoerges bor i `lib/genoptagelsesVarsel` — den regel har
  // taget fejl fire gange og hoerer ikke hjemme flettet ind i en effekt.
  //
  // Bjørn 28/9-2026, anden runde: banneret blev FOERST fjernet, fordi traaden
  // selv skriver markoeren («Dit forrige run-segment sluttede foer opgaven var
  // faerdig»). Men det stod i TOPPEN af skaermen, hvor det skubbede traaden ned
  // under den svaevende header og gav en haard kant. Nu staar det OVER
  // KOMPONISTEN — samme sted som desks banner har staaet siden 25/9 — og
  // hverken skubber traaden eller ligger i headerens spor.
  const [genoptagelse, setGenoptagelse] =
    useState<{ reason: string; message: string; continuing: boolean } | null>(null)
  const varselSpurgtRef = useRef<string | null>(null)
  const varselForrigeStatusRef = useRef<string>('')

  useEffect(() => {
    const forrige = varselForrigeStatusRef.current
    varselForrigeStatusRef.current = stream.state.status
    const sid = sessions.activeId ?? null
    const beslutning = skalSpoergeOmVarsel({
      forrige, status: stream.state.status, sessionId: sid,
      alleredeSpurgt: varselSpurgtRef.current,
    })
    if (beslutning.nulstil) varselSpurgtRef.current = null
    if (!beslutning.spoerg || !config || !sid) return
    varselSpurgtRef.current = sid
    let afbrudt = false
    hentGenoptagelsesVarsel(config, sid)
      .then((v) => { if (!afbrudt && v?.notice?.message) setGenoptagelse(v.notice) })
      .catch(() => {
        // Kan vi ikke spoerge, maa samtalen ikke gaa i staa — men lad os kunne
        // spoerge igen naeste gang sessionen aabnes.
        varselSpurgtRef.current = null
      })
    return () => { afbrudt = true }
  }, [config, sessions.activeId, stream.state.status])

  // Et nyt spoergsmaal rydder varslet: det handlede om den FORRIGE tur.
  useEffect(() => {
    if (stream.state.status === 'working') setGenoptagelse(null)
  }, [stream.state.status])

  const [panelOpen, setPanelOpen] = useState(false)

  // Fladens art ÉT sted. Fire kaldesteder henter sessioner, og de skal alle
  // fire spoerge om det samme - ellers ville en omdoebning i code-fladen
  // hente chat-listen tilbage og se ud som om samtalen forsvandt.
  const art: 'chat' | 'code' = kodeTilstand ? 'code' : 'chat'

  // ÉN vej til at oprette en samtale. Der var tre, og to af dem glemte arten:
  // blev en samtale oprettet af den FØRSTE BESKED eller af en VEDHÆFTNING mens
  // man stod i kode-fladen, fik den kind='chat' og havnede i chat-listen —
  // uden at nogen havde valgt det. Panelets knap sendte arten rigtigt hele
  // tiden; det var de stille veje ved siden af der løb med den.
  // Bjørn 21/9-2026: «kode mode skal kun oprette ny samtale i kode mode og
  // chat i chat mode».
  const opretSession = () =>
    sessions.create(config!, kodeTilstand ? 'Kode-session' : 'Ny samtale', art)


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
      .refresh(config)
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
  const [jobsAaben, setJobsAaben] = useState(false)
  useEffect(() => { if (jobsSignal > 0) setJobsAaben(true) }, [jobsSignal])
  const arbejder = stream.state.status === 'working'
  useEffect(() => {
    if (!config || !kodeTilstand) { setGit(null); return }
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
  }, [config, kodeTilstand, arbejder, ws.kind, ws.root])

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
    if (!config || !sid || !kodeTilstand) { onKontekst?.(null); return }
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
  }, [config, sessions.activeId, kodeTilstand])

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
  const unreadIds = computeUnread(sessions.sessions ?? [], lastSeen, sessions.activeId)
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
  // Enheds-reglen (19/9-2026): må DENNE telefon bruge code mode? Spørges når
  // code mode åbnes — så beskeden står der FØR man prøver, ikke først som en
  // fejl efter første besked.
  const [kodeLaast, setKodeLaast] = useState(false)
  useEffect(() => {
    if (!kodeTilstand || !config) { setKodeLaast(false); return }
    let aktiv = true
    void hentKodeAdgang(config).then((r) => { if (aktiv) setKodeLaast(!!r && r.kraevAktivt && !r.kodeTilladt) })
    return () => { aktiv = false }
  }, [kodeTilstand, config?.apiBaseUrl, config?.authToken]) // eslint-disable-line react-hooks/exhaustive-deps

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
  const nyeFra = useNyeBeskeder(sessions.activeId ?? null, sessions.messages.map((m) => String(m.id)), !scrolledUp)
  const [modalStack, setModalStack] = useState<MobileRoute[]>([])
  const [isOwner, setIsOwner] = useState(false)
  const [inHousehold, setInHousehold] = useState(false)
  const [activityRuns, setActivityRuns] = useState<import('../lib/apiClient').ActiveRunSnapshot[]>([])
  const [outboxCount, setOutboxCount] = useState(0)
  // Notifikations-feeden i Aktivitet-skærmen. `null` = endnu ikke hentet —
  // adskilt fra `[]` (hentet og tom, en god nyhed) og fra `notifFejl` (hentet
  // MISLYKKEDES — må aldrig ligne en tom liste). Samme tre tilstande som
  // desk's NotifikationsFeed.
  const [notifikationer, setNotifikationer] = useState<Notifikation[] | null>(null)
  const [notifFejl, setNotifFejl] = useState(false)
  const openRoute = useCallback((name: MobileRouteName) => {
    setModalStack((stack) => pushRoute(stack, { name }))
  }, [])
  const closeTopRoute = useCallback(() => {
    setModalStack((stack) => popRoute(stack))
  }, [])
  const isRouteOpen = useCallback((name: MobileRouteName) => topRoute(modalStack)?.name === name, [modalStack])

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (!modalStack.length) return false
      closeTopRoute()
      return true
    })
    return () => sub.remove()
  }, [closeTopRoute, modalStack.length])
  // Livstegn. Hentes ved opstart og hvert minut — hjerteslaget slår ~hvert
  // 15. minut, så tættere polling ville kun koste strøm uden at vise mere.
  const [presence, setPresence] = useState<Presence>({ state: 'unknown' })
  useEffect(() => {
    if (!config) return
    let cancelled = false
    const tick = () => {
      void fetchPresence(config).then((p) => { if (!cancelled) setPresence(p) })
    }
    tick()
    const id = setInterval(tick, 60_000)
    return () => { cancelled = true; clearInterval(id) }
  }, [config])

  // Notifikations-feeden — POLL, ikke en levende WS-forbindelse (den fik desk
  // i forrige opgave; mobilen får sit eget signal i en senere opgave, se
  // releaseLytter.ts for mønsteret). Samme 8-sekunders kadence som desk's
  // klokke, så de to flader ikke driver fra hinanden.
  const hentNotifikationerNu = useCallback(() => {
    if (!config) return
    void hentNotifikationer(config)
      .then((f) => { setNotifikationer(f.poster); setNotifFejl(false) })
      .catch(() => setNotifFejl(true))
  }, [config])
  useEffect(() => {
    if (!config) return
    hentNotifikationerNu()
    const id = setInterval(hentNotifikationerNu, 8000)
    return () => clearInterval(id)
  }, [config, hentNotifikationerNu])

  // `svar.ok` — ikke kun catch. Serveren KASTER ikke ved en almindelig fejl
  // (kortet allerede besvaret); den svarer {ok: false, fejl: "..."}, og
  // posten skal blive stående så brugeren kan se hvorfor.
  const afgoerNotif = useCallback((id: string, approved: boolean) => {
    if (!config) return Promise.resolve({ ok: false, fejl: 'Ikke forbundet.' })
    return afgoerNotifikation(config, id, approved)
  }, [config])

  // V4: aabner en post uden handling (fx `release`, `run_done`) — samme
  // regel som desk's NotifikationsFeed.tsx `aabn()`. Navigation sker altid
  // naar `session_id` findes; `/set` sendes KUN naar posten ikke er
  // `foraeldet` — en foraeldet post (ejeren kunne ikke hydreres) venter
  // stadig, og et lukket kort kan ikke komme igen gennem dedup'en paa
  // serveren.
  const aabnNotif = useCallback((p: Notifikation) => {
    if (p.session_id && config) {
      sessions.select(config, p.session_id).catch(() => undefined)
      closeTopRoute()
    }
    if (config && !p.foraeldet) void setNotifikation(config, p.id).then(hentNotifikationerNu).catch(() => undefined)
  }, [config, sessions, closeTopRoute, hentNotifikationerNu])

  const routeIntent = useCallback((intent: MobileIntent | null) => {
    if (!intent || !config) return
    if ('sessionId' in intent && intent.sessionId) {
      sessions.select(config, intent.sessionId).catch(() => undefined)
    }
    if (intent.kind === 'run' || intent.kind === 'approval') {
      openRoute('activity')
    } else if (intent.kind === 'artifact') {
      openRoute('artifacts')
    } else if (intent.kind === 'memory') {
      openRoute('settings')
    } else if (intent.kind === 'settings') {
      openRoute('settings')
    }
  }, [config, openRoute, sessions])

  useEffect(() => {
    const openUrl = ({ url }: { url: string }) => routeIntent(intentFromUrl(url))
    const sub = Linking.addEventListener('url', openUrl)
    void Linking.getInitialURL().then((url) => { if (url) routeIntent(intentFromUrl(url)) }).catch(() => undefined)
    return () => sub.remove()
  }, [routeIntent])
  const [cameraOpen, setCameraOpen] = useState(false)
  const [attachMenuOpen, setAttachMenuOpen] = useState(false)
  // FEATURE2/BUG3: valgt/taget billede lægger sig som ventende vedhæftning i
  // composeren (auto-sendes IKKE) så man kan skrive en besked til.
  // FLERE vedhæftninger pr. besked. Med kun én kunne man ikke sende to
  // skærmbilleder sammen — man skulle sende to beskeder, og så mistede Jarvis
  // sammenhængen mellem dem.
  const [pendingAttachments, setPendingAttachments] = useState<
    { id: string; uploadId?: string; uri: string; name: string; mime: string; status?: 'uploading' | 'ready' | 'error'; progress?: number }[]
  >([])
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
  const [appState, setAppState] = useState(AppState.currentState)
  const [batterySaver, setBatterySaver] = useState(false)
  const [liveSamtale, setLiveSamtale] = useState(false)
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

  const didRestore = useRef(false)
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

  // Blød session-overgang (§3.6): fade besked-fladen ind ved samtale-skift.
  const sessionFade = useRef(new Animated.Value(1)).current
  useEffect(() => {
    sessionFade.setValue(0)
    Animated.timing(sessionFade, { toValue: 1, duration: tokens.motion.durBase, useNativeDriver: true }).start()
  }, [sessions.activeId, sessionFade])

  // Notifikations-tap → åbn den relevante samtale (dyb-link). Dækker både tap
  // mens appen er åben (onForegroundEvent) og koldstart fra en notifikation
  // (getInitialNotification). session_id kommer fra den data-only FCM-besked.
  useEffect(() => {
    if (!config) return
    let cancelled = false
    const open = (sid: unknown) => {
      const id = typeof sid === 'string' ? sid : ''
      if (id) sessions.select(config, id).catch(() => undefined)
    }
    const unsub = notifee.onForegroundEvent(({ type, detail }) => {
      if (type === EventType.PRESS) {
        routeIntent(intentFromPushData(detail.notification?.data as Record<string, unknown> | undefined))
        open(detail.notification?.data?.session_id)
      }
      // Direct Reply mens appen er i forgrunden (bruger trækker shade ned).
      if (type === EventType.ACTION_PRESS && config) {
        void handleNotificationAction(config, detail).then((result) => {
          if (result === 'open') routeIntent(intentFromPushData(detail.notification?.data as Record<string, unknown> | undefined))
        })
      }
    })
    void notifee.getInitialNotification().then((n) => {
      if (!cancelled) {
        routeIntent(intentFromPushData(n?.notification?.data as Record<string, unknown> | undefined))
        open(n?.notification?.data?.session_id)
      }
    })
    return () => {
      cancelled = true
      unsub()
    }
  }, [config, routeIntent])

  useEffect(() => {
    let cancelled = false
    const refresh = () => { void loadOutbox().then((items) => { if (!cancelled) setOutboxCount(items.length) }) }
    refresh()
    const id = setInterval(refresh, 5000)
    return () => { cancelled = true; clearInterval(id) }
  }, [])

  useEffect(() => {
    if (!config || connectivity !== 'connected') return
    let cancelled = false
    const flush = async () => {
      const items = await loadOutbox()
      for (const item of items) {
        if (cancelled) return
        try {
          if (item.kind === 'chat_message') {
            stream.send(config, item.sessionId, item.text, {
              ...item.controls,
              attachmentIds: item.attachmentIds,
              attachmentBlocks: item.attachmentBlocks,
            })
          } else if (item.kind === 'approval_action') {
            if (item.action === 'approve') {
              // Approval-id'er deles mellem chat/work; endpointet er serverens sandhed.
              const { approveTool } = await import('../lib/apiClient')
              await approveTool(config, item.approvalId)
            } else {
              await denyTool(config, item.approvalId)
            }
          } else if (item.kind === 'run_action' && item.action === 'stop') {
            await cancelRunById(config, item.runId)
          }
          await removeOutboxItem(item.id)
        } catch (e) {
          await markOutboxFailed(item.id, e instanceof Error ? e.message : 'Kunne ikke sende')
        }
      }
      setOutboxCount((await loadOutbox()).length)
    }
    void flush()
    return () => { cancelled = true }
  }, [config, connectivity])

  useEffect(() => {
    if (!config) return
    sessions.refresh(config, art).catch(() => undefined)
    whoami(config)
      .then((me) => {
        setDisplayName(me.display_name || 'Jarvis')
        setIsOwner(me.role === 'owner')
        // Arkiv-indgangen følger HUSSTANDEN, ikke owner-rollen: Michelle bor
        // her og deler det rum Jarvis sanser. Serveren er stadig den ægte
        // grænse — dette skjuler bare en indgang der allerede er lukket.
        setInHousehold(livesInHousehold(me))
        if (me.role === 'owner') {
          // Owner: hele paletten (deepseek-default forrest).
          getModelOptions(config)
            .then((opts) => {
              const choices = [OWNER_DEFAULT, ...opts.map((o) => ({ model: o.model, providerChoice: o.provider, label: o.label }))]
              setModelChoices(choices)
            })
            .catch(() => {
              setModelChoices([OWNER_DEFAULT])
            })
        } else {
          // Member/guest: låst til Standard/Pro.
          setModelChoices(MEMBER_CHOICES)
        }
      })
      .catch(() => undefined)
    // Gendan den session brugeren sidst var i — OG den flade den hørte til.
    //
    // Fladen gendannes FØRST. Bjørn 12/9-2026: «appen glemmer code mode så
    // starter den stadig op i chat mode med en code session loaded». Sætter
    // man sessionen først, står man et øjeblik i chat-fladen med en
    // code-samtale og en chat-liste — præcis den modstrid han beskrev.
    if (!didRestore.current) {
      didRestore.current = true
      loadLastSession(kodeTilstand).then((plads) => {
        if (!plads) return
        if (plads.kode !== null && plads.kode !== kodeTilstand) onSkiftFlade?.(plads.kode)
        sessions.select(config, plads.id)
          .then((s) => {
            // Sessionen baerer det workspace desk sidst brugte. Uden det ville
            // headeren vise «repo» for en samtale der i virkeligheden koerer
            // paa Bjoerns egen computer.
            if (s.workspace_kind && s.workspace_root) {
              setWs({ kind: s.workspace_kind, root: s.workspace_root })
            }
            // KUN når fladen er UVIST spørger vi samtalen. Er den gemt, er den
            // brugerens eget valg, og det må ikke overskrives: skifter man
            // bevidst til chat med en code-samtale åben og lukker appen, skal
            // den åbne i chat igen — ikke hoppe tilbage til code.
            //
            // Uvist sker kun én gang pr. installation: nøglen fra før fladen
            // blev husket indeholder kun et id. Netop dér ville en code-samtale
            // lande i chat-fladen, som er det Bjørn beskrev.
            if (plads.kode === null) onSkiftFlade?.(s.kind === 'code')
          })
          .catch(() => undefined)
      })
    }
  }, [config])

  // Skift af flade henter listen om OG tager den rigtige samtale med.
  //
  // Bjørn 18/10-2026: «hvis jeg skifter fra code mode til chat mode skifter
  // chatview ikk til enten den sidste aktive session i chat mode eller ny chat
  // skærmen». Effekten hentede kun listen — `activeId` stod urørt, så man blev
  // i den samtale man kom fra, nu vist i den forkerte flade.
  //
  // Samme løsning som desk: den man FORLADER gemmes under sin egen flade, og
  // den nye flade åbner sin egen huskede samtale — eller en ny chat. Samtalen
  // slås op i listen, så en slettet samtale ikke genopstår som en tom flade.
  //
  // Foerste gang springes over - effekten ovenfor har lige hentet.
  const forrigeArt = useRef(art)
  useEffect(() => {
    if (forrigeArt.current === art) return
    const forrige = forrigeArt.current
    forrigeArt.current = art
    if (!config) return

    // Den forladte flades plads skal skrives FØR opslaget, ellers pegede den
    // stadig på den samtale vi er ved at forlade.
    const forladt = sessions.activeId
    if (forladt) void saveLastSession(forladt, forrige === 'code')

    void (async () => {
      // Listen kommer fra refresh' RETURVÆRDI, ikke fra `sessions.sessions`:
      // den closure-værdi er den FORRIGE flades liste, så opslaget nedenfor
      // ville aldrig finde den huskede samtale og altid lande på ny chat.
      const liste = await sessions.refresh(config, art).catch(() => null)
      const plads = await loadLastSession(art === 'code')
      // Kun en samtale der findes i DENNE flades liste må åbnes: ellers ville
      // et skift vise en code-samtale i chat-fladen, som er fejlen selv.
      if (plads && (liste ?? []).some((s) => s.id === plads.id)) {
        await sessions.select(config, plads.id).catch(() => undefined)
        return
      }
      sessions.newChat()
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [art, config])

  // Husk aktiv session OG flade på tværs af app-luk. Begge, altid, i samme
  // skrivning — to nøgler kan blive uenige, én kan ikke. `kodeTilstand` står
  // derfor også i afhængighederne: skifter man flade uden at skifte samtale,
  // skal det også huskes.
  useEffect(() => {
    if (sessions.activeId) void saveLastSession(sessions.activeId, kodeTilstand)
  }, [sessions.activeId, kodeTilstand])

  // Stream dør når appen baggrunder (Android dræber SSE), men kørslen fortsætter
  // server-side. Når appen kommer tilbage i forgrunden, gen-synkroniserer vi den
  // aktive session så svaret der blev færdigt mens man var væk, dukker op.
  // En «Jarvis arbejder» fra en TIDLIGERE udgave sidder fast: den var
  // `ongoing: true, autoCancel: false`, saa den kan hverken swipes vaek eller
  // udloebe. Vi viser den ikke laengere, men den forsvinder foerst naar nogen
  // annullerer den — og det gjorde vi kun ved retur til forgrunden. Ryddes
  // derfor ogsaa ved opstart, saa en koldstart efter opdateringen goer det af
  // med den. Er der ingen, er kaldet en no-op.
  useEffect(() => { void clearRunInProgressNotification() }, [])

  const appStateRef = useRef(AppState.currentState)
  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current
      appStateRef.current = next
      setAppState(next)
      if (next.match(/inactive|background/) && (stream.state.status === 'working' || serverBusy)) {
        // INGEN notifikation her. Den sagde «Du kan lukke skærmen. Runnet
        // fortsætter på serveren» hver gang man forlod appen midt i et svar —
        // og fordi den var `ongoing`, kunne den ikke swipes væk. Bjørn
        // 28/9-2026: «den skal væk». Han havde to stablet på låseskærmen.
        //
        // Selve frakoblingen bliver: streamen dør alligevel når Android
        // baggrunder appen, og `genoptagKoerende` kobler på igen ved retur.
        stream.detachForBackground()
      }
      if (prev.match(/inactive|background/) && next === 'active' && config && sessions.activeId) {
        void clearRunInProgressNotification()
        void loadBatterySaver().then(setBatterySaver)
        // KOBL PAA IGEN hvis runnet stadig kører. Det her manglede: linjen
        // nedenfor henter BESKEDER, og det dækker et run der blev færdigt mens
        // man var væk. Var det stadig i gang, var der ingen live-vej tilbage —
        // turen så død ud indtil man lukkede appen helt og startede forfra.
        stream.genoptagKoerende(config)
        // Poll-kanten skal kunne fyre igen ved retur (16/9-2026). `follow`
        // startes kun paa kanten ledig → travl, og maerket overlevede
        // baggrunden: kom man tilbage til et run der stadig koerte, saa pollen
        // travl → travl og koblede aldrig paa. Koldstart virkede, fordi en ny
        // app starter paa «ledig». Nu starter en retur det samme sted.
        //
        // Nulstilles HER og ikke ved baggrund: pollens ekstra tick naar
        // politikken skifter ville ellers starte `follow` i baggrunden. Og
        // EFTER genoptagelsen: lykkedes den, er `follow` en no-op (den roerer
        // aldrig en aktiv forbindelse); var der intet gemt, kobler den paa.
        serverBusyRef.current = false
        // Gen-synkronisér: A3 lader runnet køre færdigt server-side mens appen er
        // i baggrunden → ved retur henter vi sessionen så det færdige svar vises.
        // Begge dele: den ene dækker "blev færdig", den anden "kører endnu".
        sessions.select(config, sessions.activeId).catch(() => undefined)
      }
    })
    return () => sub.remove()
  }, [config, sessions.activeId, stream, serverBusy, activeRunId])

  // Samtaleskift: stroemmen tilhoerer den samtale den blev startet i (17/9-2026).
  // Uden dette viste en ny samtale den forriges live-svar og stod paa
  // «arbejder». Server-runnet koerer videre; gaar man tilbage, kobler pollen
  // paa igen ad samme vej som koldstart.
  useEffect(() => {
    stream.forladSession(sessions.activeId ?? null)
  }, [sessions.activeId])  // eslint-disable-line react-hooks/exhaustive-deps

  // Poll server-side run-status for den aktive session (delt sandhed). Mens et
  // run kører: vis "arbejder" (composeren blokerer send → ingen nudge-swallow).
  // Når det skifter fra kørende→færdig: hent sessionen så svaret dukker op (også
  // svar startet på en anden enhed / efter baggrund). Rører ALDRIG send-streamens
  // state (modsat den fjernede follow-subscription).
  useEffect(() => {
    if (!config || !sessions.activeId) {
      setServerBusy(false)
      serverBusyRef.current = false
      return
    }
    const sid = sessions.activeId
    // Ny samtale: kanten skal kunne fyre for DEN. Maerket var den forrige
    // samtales «travl», og saa koblede pollen aldrig paa et run i den nye.
    if (pollSidRef.current !== sid) {
      pollSidRef.current = sid
      serverBusyRef.current = false
    }
    let cancelled = false
    const tick = async () => {
      try {
        const runs = await getActiveRunSnapshot(config)
        if (cancelled) return
        const match = runs.find((r) => r.sessionId === sid)
        const busy = Boolean(match)
        const was = serverBusyRef.current
        serverBusyRef.current = busy
        setServerBusy(busy)
        setActiveRunId(match?.runId ?? '')
        // Hvert run-id er en ny strøm, også når sessionen aldrig nåede at se
        // ledig ud mellem et afbrudt run og Løkkens fortsættelse. follow()
        // dedup'er samme run og prøver igen hvis en passiv SSE er faldet af.
        if (busy) stream.follow(config, sid, match?.runId)
        // kørende → færdig: svaret er nu persisteret → hent det ind (+ stop attach).
        if (was && !busy) {
          stream.stopFollow()
          sessions.select(config, sid).catch(() => undefined)
        }
      } catch {
        /* behold sidste — ingen flicker ved netværks-blip */
      }
    }
    void tick()
    const id = policy.activeRunPollMs > 0 ? setInterval(() => void tick(), policy.activeRunPollMs) : null
    return () => {
      cancelled = true
      if (id) clearInterval(id)
    }
  }, [config, sessions.activeId, policy.activeRunPollMs])

  // Greeting vises når chatten er tom (opstart / ny samtale) — som på desktop.
  const showGreeting = sessions.messages.length === 0 && !sessions.loading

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
    if (!config) throw new Error('Log ind igen')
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
        return
      }
      await enqueueOutboxItem({
        kind: 'chat_message',
        sessionId: sessions.activeId,
        text,
        attachmentIds,
        attachmentBlocks,
        controls: tilStreamFelter(chatCfg, kodeTilstand),
      })
      setOutboxCount((await loadOutbox()).length)
      setPendingAttachments([])
      return
    }
    setPendingAttachments([])
    // Svarer han allerede, lægges beskeden i KØ og sendes når svaret er
    // færdigt (19/9-2026, som desk). Før kunne man slet ikke sende imens.
    if (stream.state.status === 'working' || serverBusy) {
      followups.enqueue(text, attachmentIds, tilStreamFelter(chatCfg, kodeTilstand), attachmentBlocks)
      return
    }
    await sendNu(text, attachmentIds, undefined, attachmentBlocks, requireReceipt)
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
  const steerAktivtRun = async (tekst: string) => {
    if (!config) throw new Error('Forbindelsen er ikke klar')
    const runId = stream.state.activeRunId || activeRunId
    if (!runId) throw new Error('Venter på run-id. Prøv igen om lidt.')
    await steerRun(config, runId, tekst)
  }

  const followups = useFollowupQueue({
    sessionId: sessions.activeId,
    busy: stream.state.status === 'working' || serverBusy,
    online: connectivity !== 'offline',
    send: (item) => sendNu(item.text, item.attachmentIds, item.controls, item.attachmentBlocks),
    steer: (item) => steerAktivtRun(item.text),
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
  // Steer-vejen er den rigtige her: teksten skubbes ind i det ventende run i
  // stedet for at vente på et run der venter på den.
  const answerPauseAsk = async (answer: string) => {
    if (!config) throw new Error('Forbindelsen er ikke klar')
    const busy = stream.state.status === 'working' || serverBusy
    if (busy && (stream.state.activeRunId || activeRunId)) {
      await steerAktivtRun(answer)
      return
    }
    await ensureSessionAndSend(answer)
  }

  // Samtale-mode (Trin 3): voice-hook. sendMessage=ensureSessionAndSend, text fra text-blocks.
  const _voiceExtract = (blocks: ContentBlock[]) =>
    (blocks || []).filter((b) => (b as { type?: string }).type === 'text')
      .map((b) => String((b as { text?: string }).text || '')).join(' ').trim()
  const voice = useVoiceConversation(config, {
    status: stream.state.status,
    blocks: stream.state.blocks,
    sendMessage: (t: string) => { void ensureSessionAndSend(t) },
    extractText: _voiceExtract,
    readAllResponses: chatCfg.stemme,
  })
  const dictation = useComposerDictation(config)
  const dictationSequence = useRef(0)
  const dictationCancelRef = useRef(dictation.cancel)
  const dictationSessionRef = useRef(sessions.activeId)
  useEffect(() => { dictationCancelRef.current = dictation.cancel }, [dictation.cancel])

  useEffect(() => {
    if (!dictation.text) return
    dictationSequence.current += 1
    setIndsaet({ tekst: dictation.text, n: dictationSequence.current })
    dictation.clearResult()
  }, [dictation.text, dictation.clearResult])

  useEffect(() => {
    if (String(appState).match(/inactive|background/)) void dictationCancelRef.current()
  }, [appState])

  useEffect(() => {
    if (dictationSessionRef.current !== sessions.activeId) {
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
  const stageAttachments = async (files: CapturedPhoto[]) => {
    if (!config || !files.length) return
    const sessionId = sessions.activeId ?? (await opretSession()).id
    const failed: string[] = []
    for (const f of files) {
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
    const pos = await getDeviceLocation(ctxPraecision).catch(() => null)
    setAttachMenuOpen(false)
    if (!pos) { Alert.alert('Ingen lokation', `Kunne ikke hente en position (${precisionLabel(ctxPraecision)}).`); return }
    setIndsaet((p) => ({ tekst: `Jeg er her: ${pos.label}`, n: p.n + 1 }))
  }

  const handleSelectSession = (sessionId: string) => {
    setPanelOpen(false)
    const s = (sessions.sessions ?? []).find((x) => x.id === sessionId)
    const count = s?.message_count ?? 0
    setLastSeen((prev) => ({ ...prev, [sessionId]: count }))
    void markSeen(sessionId, count)
    if (config) sessions.select(config, sessionId).catch(() => undefined)
  }

  const handleNewSession = () => {
    setPanelOpen(false)
    // I code-fladen faar den desk's eget navn. Der findes INGEN markoer paa en
    // code-session - hverken kolonne eller felt; maalt 12/9-2026 er «Kode-session»
    // udelukkende den titel desk's CodeView giver ved oprettelse. Derfor kan
    // listen ikke filtreres aerligt (et omdoebt navn ville forsvinde, og en
    // chat med samme titel ville dukke op), men EN NY kan godt hedde det samme
    // paa begge enheder.
    if (config) opretSession().catch(() => undefined)
  }

  const lastUserMessage = [...sessions.messages].reverse().find((message) => message.role === 'user')
  const canRetry =
    !!lastUserMessage && (stream.state.status === 'interrupted' || stream.state.status === 'error')
  // Er der overhovedet et kort at gøre plads til? Afgør om afstandsklodsen
  // nedenfor findes — en klods uden noget at holde afstand fra er bare et hul.
  // Banneret taeller med: det ligger i samme blok som kortene, og uden det
  // ville det mangle den afstandsklods der holder det over komposeren.
  const pendingPauseAsk = activePauseAsk(
    sessions.messages,
    stream.state.status === 'working' ? visibleStreamBlocks(stream.state) : [],
  )
  const hasCard = canRetry || Boolean(stream.approval && config) || Boolean(genoptagelse?.message) || Boolean(pendingPauseAsk)

  return (
    <View style={styles.root}>
      <OfflineNotice connectivity={connectivity} reconnecting={stream.reconnecting} outboxCount={outboxCount} />
      <View style={styles.flex}>
        {/* Svæver ligesom TopBar og komponisten. Som almindeligt søskende-
            element ville feltet lande i y=0 — altså BAG den svævende
            topbjælke, hvor man hverken kan se eller ramme det.
            insets.top + 52 = under bjælken; tråden ruller videre bagved. */}
        <View style={[styles.floatSearch, { top: insets.top + 52 }]} pointerEvents="box-none">
        <ChatSearchBar
          visible={soegAaben}
          messages={sessions.messages}
          onJump={(id) => listRef.current?.jumpToMessage(id)}
          onClose={() => setSoegAaben(false)}
        />
        </View>
        <Animated.View style={{ flex: 1, opacity: sessionFade }}>
          {showGreeting ? (
            <GreetingHero userName={displayName} presence={presence} />
          ) : (
            <WidgetPrompt.Provider value={widgetPrompt}>
            <MessageList
              ref={listRef}
              sessionId={sessions.activeId}
              presentation={art}
              runId={stream.state.activeRunId}
              outputTokens={stream.state.usage.output}
              topInset={topInset}
              messages={sessions.messages}
              blocks={withoutPauseAsk(visibleStreamBlocks(stream.state)) ?? []}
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
              bottomInset={liftPadding}
            />
            </WidgetPrompt.Provider>
          )}
        </Animated.View>
        {!showGreeting ? (
          <ScrollToBottom
            visible={scrolledUp && !composerFocused && sessions.messages.length >= 2}
            bottom={liftPadding + 84}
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
        <View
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
        {stream.approval && config ? (
          <ApprovalCard
            approval={stream.approval}
            onApprove={() => void stream.approve(config)}
            onDeny={() => void stream.deny(config)}
          />
        ) : null}
        {pendingPauseAsk ? (
          <PauseAndAskCard
            key={pendingPauseAsk.question}
            ask={pendingPauseAsk}
            onAnswer={answerPauseAsk}
          />
        ) : null}
        </View>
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
        {/* Tråden toner UD ned mod komponisten i stedet for at blive klippet af
            en flad kant. Bjørn 28/9-2026: «fade både ved composer og header».
            Fladen var scrim som en FLAD baggrund; den er nu gradienten her —
            transparent foroven, fuld forneden, så bunden stadig dækker. */}
        <KantFade
          retning="op"
          navn="komponist"
          // UDFOLDET: faden begynder ved komponistens OVERKANT, ikke over den.
          // Strakt 20 dp op laa den hen over kortets øverste linje, og med en
          // massiv `bg0`-flade under blev hele området bag komponisten sort.
          // Bjørn 28/9-2026: «fade skal ikke vises over composer i udfoldet
          // tilstand.. den skal starte under composers øverste linje og så er
          // den helt sort lige nu.. det skal være lige som i toppen».
          //
          // SAMMENFOLDET står den stadig 56 dp op: dér ER der tråd over
          // kortet at tone ud imod, og det var hele pointen med faden.
          over={composerFocused ? 0 : 56}
          // Dækningen af gestus-zonen kommer nu fra `under`, som forlænger
          // gradientens FULDE ende nedad — i stedet for en flade.
          under={composerFocused ? 32 : 0}
        />
        {/* Polstringen bor HER, ikke paa `floatBottom`. Faden fylder sin
            foraelders boks, og laa `paddingBottom: 16` der, stoppede faden
            16 dp over skaermens bund — traaden under den var umalet. Bjørn
            28/9-2026: «Fade går ikk helt ned til bunden af skærmen». */}
        <View style={styles.komponistIndhold} pointerEvents="box-none">
        <ResearchStatus research={stream.state.research} />
        <KodeLaastBanner vis={kodeLaast} />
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
        <Composer
        config={config}
          sessionId={sessions.activeId}
          pasteWorkspace={JSON.stringify([kodeTilstand ? 'code' : 'chat', ws.kind, ws.root])}
          pasteSendReady={connectivity !== 'offline' && !arbejder && !serverBusy}
          indsaet={indsaet}
          disabled={!config || pendingAttachments.some((a) => a.status === 'uploading')}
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
          onAttach={() => { opdaterKontekst(); setAttachMenuOpen(true) }}
          onDictate={() => {
            voice.exit()
            void dictation.start()
          }}
          onConversation={() => {
            // Ægte samtale (prøvebygning 17/9-2026): opkald over WebRTC med
            // naturlige afbrydelser. Den gamle `voice.enter()` bliver liggende
            // til den nye er afprøvet.
            void dictation.cancel()
            voice.exit()
            setLiveSamtale(true)
          }}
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
          showJumpToBottom={scrolledUp && composerFocused}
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
          onPressPermission={kodeTilstand ? () => setPermissionPickerOpen(true) : undefined}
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
        open={permissionPickerOpen}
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
            ? (tilKode) => { onSkiftFlade(tilKode); setPanelOpen(false) }
            : undefined}
          sessions={sessions.sessions}
          activeId={sessions.activeId}
          onSelectSession={handleSelectSession}
          onNewSession={handleNewSession}
          workingIds={activeRunIds}
          unreadIds={unreadIds}
          onSessionAction={(h) => {
            if (!config) return
            // Handlingen udfoeres OG listen hentes igen. Uden opfriskningen
            // ville en fastgjort samtale blive staaende hvor den var, og en
            // slettet blive staaende helt — serveren er den der bestemmer
            // raekkefoelgen, ikke klienten.
            const efter = () => { void sessions.refresh(config, art) }
            if (h.slags === 'rename' && h.titel) {
              void renameSession(config, h.id, h.titel).then(efter).catch(() => undefined)
            } else if (h.slags === 'delete') {
              void deleteSession(config, h.id).then(() => {
                // Slettede man den man stod i, skal skaermen ikke blive ved med
                // at vise en samtale der ikke findes.
                if (sessions.activeId === h.id) void sessions.refresh(config, art)
                efter()
              }).catch(() => undefined)
            } else if (h.slags === 'flags' && h.flags) {
              void setSessionFlags(config, h.id, h.flags).then(efter).catch(() => undefined)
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
            if (config) {
              void getActiveRunSnapshot(config).then(setActivityRuns).catch(() => undefined)
              void loadOutbox().then((items) => setOutboxCount(items.length))
            }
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
        onSearch={() => setSoegAaben(true)}
        cfg={chatCfg}
        kodeFlade={kodeTilstand}
        modeller={modelChoices.filter((c) => c.model)}
        onChange={(next) => {
          const sid = sessions.activeId
          if (!sid) return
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
        <JobsPanel aaben={jobsAaben} onClose={() => setJobsAaben(false)} config={config} />
      ) : null}

      {config ? (
        <WorkspacePicker
          aaben={wsAaben}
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
          onGenhent={hentNotifikationerNu}
          onAabn={aabnNotif}
        />
      </Modal>

      <Modal visible={cameraOpen} animationType="slide" onRequestClose={() => setCameraOpen(false)}>
        <CameraCapture onCapture={handleCapture} onClose={() => setCameraOpen(false)} />
      </Modal>

      <LiveSamtale
        config={config ?? null}
        sessionId={sessions.activeId ?? null}
        aaben={liveSamtale}
        onLuk={() => { setLiveSamtale(false); if (config && sessions.activeId) sessions.select(config, sessions.activeId).catch(() => undefined) }}
      />
      <VoiceOverlay
        active={voice.active}
        state={voice.state}
        lastProvider={voice.lastProvider}
        level={voice.level}
        problem={voice.problem}
        interrupt={voice.interrupt}
        workingStep={stream.state.workingStep}
        approval={stream.approval && config ? stream.approval : null}
        onApprove={config ? () => void stream.approve(config) : undefined}
        onDeny={config ? () => void stream.deny(config) : undefined}
        startListening={voice.startListening}
        stopListening={voice.stopListening}
        exit={voice.exit}
        onCameraContext={() => {
          voice.exit()
          setCameraOpen(true)
        }}
      />
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: tokens.color.bg0
  },
  flex: {
    flex: 1
  },
  floatSearch: {
    position: 'absolute',
    left: 0,
    right: 0,
    zIndex: 5
  },
  floatBottom: {
    position: 'absolute',
    left: 0,
    right: 0,
    // INGEN polstring her — se `komponistIndhold` nedenfor. Faden fylder
    // denne boks, og polstring ville efterlade den nederste stribe umalet.
    zIndex: 5,
    // INGEN baggrundsfarve her. Den halvgennemsigtige flade ligger i
    // <KantFade> som en GRADIENT — transparent foroven, fuld scrim forneden.
    // Bunden er dermed stadig dækket (tråden må ikke lække ud i gestus-zonen
    // nedenfor), men overkanten toner ud i stedet for at begynde ved en streg.
    // Som en flad farve gav den en skarp kant, fordi baggrunden selv er sort:
    // 72 % sort oven på sort er stadig sort. Bjørn 28/9-2026.
  },
  // Under komponisten ligger enhedens gestus-zone. Uden en bund her lyste en
  // smal stribe tråd igennem dernede — teksten rullede korrekt bagved, men
  // fortsatte forbi den flade der skulle dække den. Bunden bor derfor her,
  // ét niveau inde, saa <KantFade> kan gaa helt ned til skaermens kant.
  komponistIndhold: { paddingBottom: 16 }
})
