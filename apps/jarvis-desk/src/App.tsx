import { useDeskHistory, type RoutineLocation } from './hooks/useDeskHistory'
import { ArtifactNavigation } from './contexts/ArtifactNavigation'
import { SourceLibraryProvider } from './contexts/SourceLibrary'
import { SteerReceipts } from './contexts/SteerReceipts'
import { erKodeSamtale } from './lib/sessionGroups'
import { GenoptagelsesVarselHost } from './components/feedback/GenoptagelsesVarselHost'
import { useState, useEffect, useLayoutEffect, useMemo, useCallback, lazy, Suspense, type ReactNode } from 'react'
import { UpdateHost } from './components/shell/UpdateHost'
import { DependencyCard } from './components/shell/DependencyCard'
import { useSettings } from './hooks/useSettings'
import { SessionProvider } from './contexts/SessionContext'
import { TrayActivity } from './components/shell/TrayActivity'
import { StreamProvider } from './contexts/StreamContext'
import { PwaRunUpdateHost, PwaUpdateHost } from './components/PwaUpdateHost'
import { PermissionProvider } from './contexts/PermissionContext'
import { usePermission } from './hooks/usePermission'
import { useStream } from './hooks/useStream'
import { AppActionCard } from './components/rich/AppActionCard'
import { resolveAppAction } from './lib/appAction'
import { PanelProvider } from './contexts/PanelContext'
import { UiPanelWatcher } from './components/UiPanelWatcher'
import { RefAabnHost } from './components/RefAabnHost'
import { ViewRequestWatcher } from './components/ViewRequestWatcher'
import { AiTransparencyNotice } from './components/AiTransparencyNotice'
import { GlobalShortcuts } from './components/GlobalShortcuts'
import { ApprovalNotifier } from './components/ApprovalNotifier'
import { NotifikationsToast } from './components/shell/NotifikationsToast'
import { PresenceHost } from './components/PresenceHost'
import { TakeoverHost } from './components/shell/TakeoverHost'
import { SessionSearch } from './components/SessionSearch'
import { usePanel } from './hooks/usePanel'
import { SplitLayout } from './components/panel/SplitLayout'
import { InspectorPanel } from './components/panel/InspectorPanel'
import { useSessions } from './hooks/useSessions'
import { laesFoldetValg, gemFoldet } from './lib/sidebarBredde'
import { genopretWebPush } from './pwa/webPush'
import { routineFraUrl, sessionFraUrl, urlUdenSession } from './pwa/deepLink'
import { SetupScreen } from './views/SetupScreen'
import { ChatView } from './views/ChatView'
import { PrivacyDialog } from './components/PrivacyDialog'
import { BugRapport } from './components/BugRapport'
import { SettingsModal } from './components/settings/SettingsModal'
import { CoworkView } from './views/CoworkView'
import { emitZone, type Zone } from './lib/coworkZone'
import {
  isSettingsZone,
  onOpenSettingsModal,
  openSettingsModal,
  type SettingsOpenTarget,
} from './lib/settingsModal'
import { CodeView } from './views/CodeView'
import { BrowserCodeGate } from './components/code/BrowserCodeGate'
import { BrowserDeviceApprovalHost } from './components/BrowserDeviceApprovalHost'
import { ChatFlowProvider } from './contexts/ChatFlowContext'
import { appGate } from './lib/appGate'
import { parseNexusLink } from '../../../packages/nexus-client/links.js'
import { NEXUS_OPEN_EVENT } from './plugins/nexus/manifest'
const NexusView = lazy(() => import('./views/NexusView').then(m => ({ default: m.NexusView })))
import { MemoryView } from './views/MemoryView'
import { SchedulingView } from './views/SchedulingView'
import { ImageGalleryView } from './views/ImageGalleryView'
import { ArtifactsView } from './views/ArtifactsView'
import { RoutinesView } from './views/RoutinesView'
import { RoutineEditor } from './components/routines/RoutineEditor'
import type { Routine } from './lib/routinesApi'
import { Sidebar, modeFor, type Surface } from './components/shell/Sidebar'
import type { Mode } from './components/shell/ModeDropdown'
import { WebSidebarFrame } from './components/shell/WebSidebarFrame'
// OpmaerksomhedsVaert fjernet (Bjørn 29/9-2026): det lille arbejder-felt i
// højre nederste hjørne skulle ud. Komponenten er bevaret — kun renderingen
// er fjernet. Genaktiveres med: import + <OpmaerksomhedsVaert setSurface={setSurface} />
import { DESK_CHROME } from './lib/deskChrome'
import { StatusBar } from './components/shell/StatusBar'
import './styles/tokens.css'
import './styles/app.css'
import './styles/chat-viewport.css'
import './styles/message-rail.css'
import './styles/greeting.css'
import './styles/liveness.css'
import './styles/environment-inspector.css'
import './styles/cheap-lane.css'
import './styles/cowork-categories.css'
import './styles/arbejde-side.css'
import './styles/desk-settings.css'
import './styles/raekkevisning.css'
import './styles/chat-reading.css'
// 21/10-2026: matematik. KaTeX' egne fonte følger med bundlet via Vite.
import 'katex/dist/katex.min.css'
import './styles/web-sidebar.css'
import './styles/routines.css'
import './styles/koerer-nu.css'
import './styles/git-panel.css'
import './styles/desk-panels.css'
import './styles/desk-tool-panels.css'

/** App = ren wiring. SettingsProvider er wrappet i main.tsx, så useSettings
 *  virker her. Ikke-konfigureret → SetupScreen. Ellers shell med aktiv flade. */
export function App() {
  const { settings, auth, authStatus, isConfigured, update } = useSettings()
  const [surface, setSurface] = useState<Surface>('chat')

  // Adskillelse (Bjørn 06/12-2026): Indstillinger åbnes som én selvstændig
  // modal oven på den aktuelle flade i stedet for at navigere til Arbejde.
  // Eksisterende kald med `surface = 'settings'` (konto-menu, genvej,
  // SecondaryNav, open_ui_panel) fanges her uden at ændre den aktive flade.
  const handleSurface = useCallback((next: Surface) => {
    if (next === 'settings') {
      openSettingsModal('general')
      return
    }
    setSurface(next)
  }, [])

  // useMemo, ikke et frisk objekt-literal (8/9-2026). Alle fire providers
  // afhænger af `cfg`; et nyt objekt pr. render ville enten få dem til at
  // gen-hente ved hver render, eller — fordi App sjældent re-renderer — aldrig.
  // Session-listen ramte det sidste: den blev hentet én gang ved mount og
  // aldrig igen, så Bjørn måtte skifte til cowork og tilbage for at se nye
  // samtaler. Samme fejl som ArtifactPanel havde.
  //
  // OVER de tidlige returns (rettet 9/9-2026). Foerste udgave laa under dem,
  // og saa koerte hooket ikke saa laenge `settings` var null — men gjorde det
  // saa snart de ankom. React taeller hooks pr. render: «Rendered more hooks
  // than during the previous render», minified #310, og hele visningen faldt.
  // Et hook maa aldrig staa efter en betinget return.
  const cfg = useMemo(
    () => ({
      apiBaseUrl: settings?.apiBaseUrl ?? '',
      authToken: settings?.authToken ?? null,
    }),
    [settings?.apiBaseUrl, settings?.authToken],
  )

  if (!settings) return __WEB_BUILD__ ? <PwaUpdateHost /> : null
  if (!isConfigured) return <><SetupScreen onSave={(cfg) => void update(cfg)} />{__WEB_BUILD__ && <PwaUpdateHost />}</>
  // Beslutningen om der FINDES en identity træffes ét sted — se lib/appGate.ts.
  // Den lå før her, udledt af `authStatus`, og det kastede i Electron: der er
  // `authStatus` `undefined`, så ingen af de to daværende grene matchede, og
  // `identity={auth!}` læste `user_id` på null (målt 15/10-2026).
  const gate = appGate(authStatus, auth)
  if (gate === 'offline') {
    return <><div className="setup" role="status">Ingen forbindelse til Jarvis. Prøv igen, når serveren er tilgængelig.</div>{__WEB_BUILD__ && <PwaUpdateHost />}</>
  }
  if (gate === 'loading') {
    return <><div className="setup" role="status">Kontrollerer login…</div>{__WEB_BUILD__ && <PwaUpdateHost />}</>
  }

  return (
    <ChatFlowProvider config={cfg} identity={auth!}>
    <SessionProvider config={cfg} onRestore={(s) => handleSurface(s)}>
      <StreamProvider config={cfg}>
        {__WEB_BUILD__ ? <PwaRunUpdateHost /> : <TrayActivity config={cfg} />}
        <PermissionProvider config={cfg}>
          <PanelProvider defaultWidth={480}>
            <Shell
              surface={surface}
              setSurface={handleSurface}
              role={auth?.role ?? 'guest'}
              currentUserId={auth?.canonical_user_id || auth?.user_id || ''}
              userName={auth?.display_name ?? 'Bruger'}
              model={settings.defaultModel}
            />
            <UiPanelWatcher config={cfg} setSurface={handleSurface} />
            <RefAabnHost setSurface={handleSurface} />
            <ViewRequestWatcher config={cfg} />
            {/* OpmaerksomhedsVaert fjernet (Bjørn 29/9-2026) */}
            <AiTransparencyNotice onNavigate={handleSurface} />
            <UpdateHost />
            <DependencyHost />
          </PanelProvider>
        </PermissionProvider>
      </StreamProvider>
    </SessionProvider>
    </ChatFlowProvider>
  )
}

interface DepsBridge {
  detect: () => Promise<{ tool: string; present: boolean }[]>
  install: (tool: string) => Promise<{ ok: boolean; log?: string }>
}
function depsBridge(): DepsBridge | undefined {
  return (window as unknown as { jarvisDesk?: { deps?: DepsBridge } }).jarvisDesk?.deps
}

/** Detekterer manglende værktøjer ved opstart og tilbyder at installere dem. */
function DependencyHost() {
  const [missing, setMissing] = useState<string[]>([])
  const [busy, setBusy] = useState('')
  const [dismissed, setDismissed] = useState(false)
  useEffect(() => {
    const d = depsBridge()
    if (!d) return
    let cancelled = false
    void d.detect().then((tools) => {
      if (!cancelled) setMissing(tools.filter((t) => !t.present).map((t) => t.tool))
    }).catch(() => { /* ignore */ })
    return () => { cancelled = true }
  }, [])
  if (dismissed) return null
  const onInstall = (tool: string) => {
    const d = depsBridge()
    if (!d || busy) return
    setBusy(tool)
    void d.install(tool).then((r) => {
      if (r.ok) setMissing((m) => m.filter((t) => t !== tool))
    }).finally(() => setBusy(''))
  }
  return <DependencyCard missing={missing} onInstall={onInstall} onDismiss={() => setDismissed(true)} busy={busy} />
}

/** Lægger den trækbare split om den aktive view; panel viser det åbne artifact. */
function ShellWithPanel({ children }: { children: ReactNode }) {
  const panel = usePanel()
  const { settings } = useSettings()
  // useMemo, ikke et frisk objekt-literal (7/9-2026): ArtifactPanel'ets
  // fetch-effekt afhænger af `config`, så et nyt objekt ved HVER render fik
  // panelet til at nulstille indholdet og genhente ~hvert sekund — det så ud
  // som blink, og scroll-positionen røg med. Panelet var ubrugeligt for lange
  // filer.
  const config = useMemo(
    () => (settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined),
    [settings?.apiBaseUrl, settings?.authToken],
  )
  return (
    <SplitLayout
      open={panel.open}
      width={panel.width}
      onResize={panel.resize}
      panel={<InspectorPanel
        target={panel.target}
        trail={panel.trail}
        page={panel.page}
        canGoBack={panel.canGoBack}
        onBack={panel.back}
        onClose={panel.close}
        onOpenTarget={panel.openTarget}
        config={config}
      />}
    >
      {children}
    </SplitLayout>
  )
}

function Shell({
  surface,
  setSurface,
  role,
  currentUserId,
  userName,
  model,
}: {
  surface: Surface
  setSurface: (s: Surface) => void
  role: 'owner' | 'partner' | 'member' | 'guest'
  currentUserId: string
  userName: string
  model: string
}) {
  const { activeId, sessions, select, skiftMode, newChat } = useSessions()
  const { settings } = useSettings()
  const panel = usePanel()
  const apiBaseUrl = settings?.apiBaseUrl
  const authToken = settings?.authToken ?? null
  const cfg = useMemo(
    () => apiBaseUrl ? { apiBaseUrl, authToken } : undefined,
    [apiBaseUrl, authToken],
  )
  // Web-push: gen-etablér abonnementet ved opstart, men KUN hvis tilladelsen
  // allerede er givet (side-67aea8c5b6). Spørger aldrig af sig selv — browseren
  // kræver en brugerhandling, og et prompt ved hver opstart ville være støj.
  useEffect(() => {
    if (!settings?.apiBaseUrl) return
    void genopretWebPush({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken })
  }, [settings?.apiBaseUrl, settings?.authToken])
  // The navigation stack stores only IDs. Never reuse a previous login's selection.
  const [picked, setPicked] = useState<{ config: typeof cfg; owner: string; location: RoutineLocation }>()
  const routine = picked && picked.config === cfg && picked.owner === currentUserId ? picked.location : undefined
  const valgtRutineId = routine?.id
  const chooseRoutine = useCallback((location?: RoutineLocation) =>
    setPicked(location ? { config: cfg, owner: currentUserId, location } : undefined), [cfg, currentUserId])
  const setValgtRutineId = useCallback((id: string) => chooseRoutine({ id, tab: 'overview' }), [chooseRoutine])

  // Deep-link fra en web-push (6/11-2026). Service workeren bygger
  // `/?session=<id>` naar brugeren trykker paa en notifikation, men INGEN i
  // appen laeste parameteren: klikket fokuserede vinduet, navigerede til en URL
  // appen ignorerede, og notifikationen lukkede sig — den «forsvandt» uden at
  // foere nogen steder hen (maalt: `?session=` fandtes kun i service-worker.ts).
  // Vi laeser den derfor her, kalder den SAMME `select()` som sidepanelet
  // bruger, og rydder parameteren saa et refresh ikke springer igen.
  useEffect(() => {
    if (typeof window === 'undefined') return
    const fraPush = sessionFraUrl(window.location.search)
    const fraRutine = routineFraUrl(window.location.search)
    if (!fraPush && !fraRutine) return
    if (fraPush) select(fraPush)
    if (fraRutine) {
      setValgtRutineId(fraRutine)
      setSurface('routines')
    }
    window.history.replaceState(
      {},
      '',
      urlUdenSession(window.location.search, window.location.pathname, window.location.hash),
    )
  }, [select, setSurface, setValgtRutineId])
  // Inspektoren er en delt rude i højre side; sessionspanelet fra et notifikationskort er flydende og lå oven på
  // den, så et agentkort (session + inspector) skjulte inspectoren. Bredden gives videre som CSS-variabel.
  useEffect(() => {
    const el = document.documentElement
    el.style.setProperty('--inspektor-bredde', panel.open ? `${panel.width}px` : '0px')
    return () => { el.style.removeProperty('--inspektor-bredde') }
  }, [panel.open, panel.width])
  const [search, setSearch] = useState<{ page: 'sessions' | 'library'; config: typeof cfg; owner: string }>()
  const openSearch = (page: 'sessions' | 'library') => {
    if (__WEB_BUILD__ && window.matchMedia?.('(max-width: 600px)').matches) setSidebarFoldet(true)
    setSearch({ page, config: cfg, owner: currentUserId })
  }
  // Sidepanelet foldet sammen til en skinne (Bjørn 4/12-2026). Desk manglede
  // den knap PWA'en har haft siden 18/10; tilstanden huskes pr. maskine.
  // PWA'en starter foldet ind (18/10-2026) indtil brugeren selv vaelger; desk
  // starter udfoldet. Et gemt valg vinder over begge, saa den ene kilde ogsaa
  // daekker den anden flade.
  const [sidebarFoldet, setSidebarFoldet] = useState<boolean>(() => laesFoldetValg() ?? __WEB_BUILD__)
  useEffect(() => { gemFoldet(sidebarFoldet) }, [sidebarFoldet])
  const [privacyOpen, setPrivacyOpen] = useState(false)
  const [settingsModal, setSettingsModal] = useState<SettingsOpenTarget | null>(null)
  useEffect(() => onOpenSettingsModal((target) => setSettingsModal(target)), [])
  useEffect(() => {
    const open = () => { setSettingsModal(null); setSurface('nexus') }
    const openLink = () => { if (parseNexusLink(window.location.hash)) open() }
    window.addEventListener(NEXUS_OPEN_EVENT, open)
    window.addEventListener('hashchange', openLink)
    openLink()
    return () => { window.removeEventListener(NEXUS_OPEN_EVENT, open); window.removeEventListener('hashchange', openLink) }
  }, [setSurface])

  // Fejl-rapporten bor her og ikke i Sidebar, af samme grund som
  // privatlivs-dialogen: begge er `<dialog>`-elementer der skal ligge i
  // top-laget MIDT på skærmen, ikke inde i sidens kolonne-layout.
  const [bugOpen, setBugOpen] = useState(false)
  const [routineReturnMode, setRoutineReturnMode] = useState<'chat' | 'code'>('chat')
  const [editingRoutine, setEditingRoutine] = useState<Routine | null>(null)
  const navigate = (next: Surface, location?: RoutineLocation) => {
    if (next === 'routines') chooseRoutine(location)
    if (next === 'routines' && surface !== 'routines' && surface !== 'routine-editor') {
      setRoutineReturnMode(modeFor(surface) === 'code' ? 'code' : 'chat')
    }
    setSurface(next)
  }

  const openRoutine = (id: string) => navigate('routines', { id, tab: 'overview' })
  const history = useDeskHistory(cfg, currentUserId, surface, activeId, select, navigate, newChat, routine)
  const closeInspector = panel.close
  useLayoutEffect(() => { closeInspector() }, [activeId, currentUserId, cfg, closeInspector])
  const openSession = (id: string, defaultMode: 'chat' | 'code' = 'chat') => {
    const known = sessions.find(s => s.id === id)
    select(id)
    navigate(known ? (known.kind === 'code' ? 'code' : 'chat') : defaultMode)
  }

  // Mode-vælgeren. ADSKILT fra `navigate`, fordi et modeskift også skal skifte
  // samtale — og fordi `navigate` kaldes af sessionsklik, hvor klikket netop
  // HAR valgt en samtale. Blandede man dem, ville modeskiftet overskrive det
  // klik brugeren lige lavede (Bjørn 18/10-2026).
  const skiftFlade = (m: Mode) => {
    // `cowork` er en FLADE, ikke en samtaletype: sessioner er kun chat eller
    // code. Samme normalisering som sidebaren bruger til gruppe-filtrering —
    // ellers ville et skift til Arbejde lede efter en samtale der ikke findes.
    const fra: 'chat' | 'code' = modeFor(surface, routineReturnMode) === 'code' ? 'code' : 'chat'
    const til: 'chat' | 'code' = m === 'code' ? 'code' : 'chat'
    if (fra !== til) skiftMode(fra, til)
    setSurface(m)
  }
  return (
    <WebSidebarFrame web={__WEB_BUILD__} foldet={sidebarFoldet} onFold={() => setSidebarFoldet((f) => !f)} sidebar={
      <Sidebar history={history} onLibrary={() => openSearch('library')} surface={surface} onSurface={navigate} onMode={skiftFlade} routineReturnMode={routineReturnMode} userName={userName} onSearch={() => openSearch('sessions')}
               foldet={sidebarFoldet} onFold={() => setSidebarFoldet((f) => !f)}
               onOpenBug={() => setBugOpen(true)}
               onOpenRoutine={openRoutine}
               onOpenAgent={(agent) => panel.openTarget({ type: 'agent', agent, canMessage: true })} />
    }>
      <main className="main">
        <SourceLibraryProvider>
        <ShortcutsHost setSurface={setSurface} onSearch={() => openSearch('sessions')} />
        <PresenceHost />

        <SessionSearch
          open={!!search && search.config === cfg && search.owner === currentUserId}
          initial={search?.page}
          onHit={hit => history.openHit({ ...hit, kind: hit.kind ?? (sessions.find(s => s.id === hit.session_id)?.kind === 'code' ? 'code' : 'chat') })}
          indexes={{
            recent: sessions,
            sessionIds: new Set(sessions.map(s => s.id)),
            session: id => { openSession(id); setSearch(undefined) },
            artifact: target => { history.openArtifact(target); setSearch(undefined) },
            gallery: () => { navigate('gallery'); setSearch(undefined) },
          }}
          config={cfg}
          onSelect={openSession}
          onClose={() => setSearch(undefined)}
          erEjer={role === 'owner'}
          // Paletten kan nu ogsaa NAVIGERE (6/9-2026). «settings:x» aabner den
          // selvstaendige indstillingsmodal oven paa den aktuelle flade; «zone:x»
          // gaar til Arbejde (eller indstillingsmodalen for legacy settings-zoner);
          // «surface:x» skifter flade.
          onNavigate={(id) => {
            if (id.startsWith('settings:')) {
              openSettingsModal(id.slice(9))
            } else if (id.startsWith('zone:')) {
              const z = id.slice(5)
              if (isSettingsZone(z)) {
                openSettingsModal(z)
              } else {
                setSurface('cowork')
                emitZone(z as Zone)
              }
            } else if (id.startsWith('surface:')) {
              navigate(id.slice(8) as Surface)
            }
          }}
        />
        <ApprovalNotifierHost />
        {!__WEB_BUILD__ && <BrowserDeviceApprovalHost config={cfg} />}
        <GenoptagelsesVarselHost sessionId={activeId} />
        <AppActionHost setSurface={setSurface} />
        <TakeoverHost surface={surface} setSurface={setSurface} />
        <ArtifactNavigation.Provider key={JSON.stringify([apiBaseUrl, currentUserId, role])} value={{
          goToMessage: activeId && (surface === 'chat' || surface === 'code')
            ? id => history.openHit({ session_id: activeId, kind: surface, message_id: id, title: '', snippet: '' })
            : undefined,
          openOrigin: id => {
            const origin = sessions.find(s => s.id === id)
            if (!origin) return false
            select(id)
            navigate(erKodeSamtale(origin) ? 'code' : 'chat')
            return true
          },
          openFile: file => {
            const origin = sessions.find(s => s.id === file.origin && erKodeSamtale(s))
            history.openCodeFile(file, surface === 'code' ? activeId : origin?.id ?? null)
          },
        }}>
        <SteerReceipts>
        <ShellWithPanel>
          {/* Chat-fladen er IKKE gated (5/12-2026): enhedsgodkendelse og remote
              control gaelder code mode. Chat mode skal virke som den altid har
              gjort, ogsaa i en browser der ikke er godkendt. */}
          {surface === 'chat' && (
            <ChatView destination={history.entry}
              sessionId={activeId}
              userName={userName}
              onOpenRoutine={openRoutine} onOpenPrivacy={() => setPrivacyOpen(true)}
            />
          )}
          {surface === 'cowork' && <CoworkView
            role={role}
            sessionId={activeId}
            currentUserId={currentUserId}
            onEditRoutine={(routine) => { setEditingRoutine(routine); setSurface('routine-editor') }}
          />}
          {surface === 'code' && (
            __WEB_BUILD__ ? (
              <BrowserCodeGate config={cfg!}>
                <CodeView destination={history.entry}
                  sessionId={activeId}
                  userName={userName}
                  role={role}
                  onOpenRoutine={openRoutine} onOpenPrivacy={() => setPrivacyOpen(true)}
                />
              </BrowserCodeGate>
            ) : (
              <CodeView destination={history.entry}
                sessionId={activeId}
                userName={userName}
                role={role}
                onOpenRoutine={openRoutine} onOpenPrivacy={() => setPrivacyOpen(true)}
              />
            )
          )}
          {surface === 'nexus' && <Suspense fallback={<p role="status">Åbner Nexus…</p>}><NexusView config={cfg} currentUserId={currentUserId} /></Suspense>}
          {surface === 'memory' && <MemoryView role={role} />}
          {surface === 'gallery' && <ImageGalleryView onOpenSession={openSession} onOpenChat={() => setSurface('chat')} />}
          {surface === 'artifacts' && <ArtifactsView target={history.entry?.artifact} onNavigate={history.openArtifact} />}
          {surface === 'scheduling' && <SchedulingView role={role} />}
          {surface === 'routines' && <RoutinesView
            config={cfg!}
            currentUserId={currentUserId}
            role={role}
            initialRoutineId={valgtRutineId}
            initialTab={routine?.tab} runId={routine?.runId} onNavigate={chooseRoutine}
            onOpenSession={(id, mode) => { select(id); setSurface(mode) }}
            onClose={() => setSurface(routineReturnMode)}
            onEdit={(routine) => { setEditingRoutine(routine); setSurface('routine-editor') }}
          />}
          {surface === 'routine-editor' && <RoutineEditor
            config={cfg!}
            routine={editingRoutine}
            originSessionId={activeId}
            originMode={sessions.find((session) => session.id === activeId)?.kind}
            onClose={() => setSurface('routines')}
            onSaved={() => setSurface('routines')}
          />}
        </ShellWithPanel>
        </SteerReceipts>
        </ArtifactNavigation.Provider>
        {privacyOpen && <PrivacyDialog config={cfg} onClose={() => setPrivacyOpen(false)} />}
        {bugOpen && <BugRapport config={cfg} onClose={() => setBugOpen(false)} />}
        {settingsModal && (
          <SettingsModal
            initialCategory={settingsModal.category}
            focusSection={settingsModal.focusSection}
            role={role}
            config={cfg}
            onClose={() => setSettingsModal(null)}
          />
        )}
        {DESK_CHROME.statusbar && <StatusBar model={model} sessionId={activeId} />}
        {/* Toasterne fra notifikations-feeden. De bor i Shell og ikke i en
            enkelt flade, saa en godkendelse ogsaa naar frem naar man staar i
            kode- eller arbejds-fladen — det er praecis dér man ikke kigger
            paa klokken.

            IKKE i PWA'en (Bjørn 18/10-2026: «notifikations toast skal ikk
            vises i pwa mode»). Browseren har sin egen kanal: web-push til
            operativsystemet, som naar frem ogsaa naar fanen er lukket — det
            kan en toast i DOM'en ikke. To kanaler for samme besked betyder
            at man faar den to gange, og toasten oveni en systemnotifikation
            er kun stoej. Desk har ingen web-push, saa der er toasten den
            eneste vej til en godkendelse mens man staar i en anden flade. */}
        {!__WEB_BUILD__ && (
          <NotifikationsToast
            config={cfg ?? null}
            onAabenSession={(id) => { if (id) select(id); setSurface('chat') }}
          />
        )}
        </SourceLibraryProvider>
      </main>
    </WebSidebarFrame>
  )
}

/** Wirer globale tastaturgenveje med stream-status + surface-skift. */
function ShortcutsHost({ setSurface, onSearch }: { setSurface: (s: Surface) => void; onSearch: () => void }) {
  const stream = useStream()
  return (
    <GlobalShortcuts
      working={stream.status === 'working'}
      onStop={() => { void stream.abort() }}
      onSettings={() => setSurface('settings')}
      onSearch={onSearch}
    />
  )
}

/** Wirer OS-notifikation til afventende godkendelser (Electron gater fokus selv). */
function ApprovalNotifierHost() {
  const stream = useStream()
  const alle = stream.pendingApprovals ? Object.values(stream.pendingApprovals) : []
  const p = stream.pendingApproval ?? alle[alle.length - 1] ?? null
  return (
    <ApprovalNotifier
      approvalId={p?.approvalId ?? null}
      tool={p?.tool}
      action={p?.action}
      notify={(title, body) => {
        const b = (window as unknown as {
          jarvisDesk?: { notifyTaskDone?: (t: string, b: string) => Promise<void> }
        }).jarvisDesk
        void b?.notifyTaskDone?.(title, body)
      }}
    />
  )
}

/** Viser AppActionCard når Jarvis har anmodet om et mode/permission-skift.
 *  Renderes inde i Shell (har adgang til Stream + Permission + setSurface).
 *  Jarvis kan kun ANMODE — kun brugerens klik skifter noget. */
function AppActionHost({ setSurface }: { setSurface: (s: Surface) => void }) {
  const stream = useStream()
  const { setPermission } = usePermission()
  const pending = stream.pendingAppAction
  if (!pending) return null
  return (
    <div className="appaction-host">
      <AppActionCard
        action={pending.action}
        reason={pending.reason}
        onApprove={() => {
          resolveAppAction(
            pending.action,
            {
              setSurface: (s) => setSurface(s),
              setPermission,
              armAutoContinue: stream.armAutoContinue,
            },
            pending.originalMessage,
          )
          stream.clearAppAction()
        }}
        onReject={() => stream.clearAppAction()}
      />
    </div>
  )
}
