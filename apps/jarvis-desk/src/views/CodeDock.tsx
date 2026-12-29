import type { CodeFile } from '../contexts/ArtifactNavigation'
import { useEffect, useState, type ComponentProps } from 'react'
import { LayoutList, Terminal, Folder, Diff, Globe } from 'lucide-react'
import type { usePanel } from '../hooks/usePanel'
import type { DockToolPanel } from '../components/panel/DeskDock'
import { useDockColumn, useDockPanel } from '../hooks/useDockColumn'
import { usePersistedState } from '../hooks/usePersistedState'
import { TerminalPanel } from '../components/panel/TerminalPanel'
import { FilesPanel } from '../components/panel/FilesPanel'
import { JobsPanel } from '../components/shell/JobsPanel'
import { SideOpgaveListe } from '../components/shell/SideOpgaveListe'
import { ChangesPanel } from '../components/shell/ChangesPanel'
import { JarvisBrowserPanel } from '../components/browser/JarvisBrowserPanel'
import { DesktopPanel } from '../components/desktop/DesktopPanel'
import { ArtifactsPanel } from '../components/panel/ArtifactsPanel'
import { PlansPanel } from '../components/panel/PlansPanel'
import { PrPanel } from '../components/panel/PrPanel'
import { AgentPanel } from '../components/AgentPanel'
import { UsagesPanel } from '../components/UsagesPanel'

export function useCodeDock() {
  const toolsColumn = useDockColumn('tools')
  const envColumn = useDockColumn('env')
  const [filesOpen, setFilesOpen, filesMounted] = useDockPanel('files', toolsColumn) // selvstændigt fil-panel
  const [terminalOpen, setTerminalOpen, terminalMounted] = useDockPanel('terminal', toolsColumn) // selvstændigt terminal-panel
  const [highlightPath, setHighlightPath] = useState<string>('') // Jarvis-styret highlight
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
  const envMounted = envColumn.started && (envManual ?? envWide)
  const envOpen = envMounted && !envColumn.folded

  // Baggrundsjob: panelet henter selv naar det er aabent. HER hentes kun
  // TAELLEREN, saa ikonet kan sige om noget koerer uden at man skal aabne det.
  const [jobsOpen, setJobsOpen, jobsMounted] = useDockPanel('jobs', toolsColumn)
  // Taelleren for koerende job. Den stod paa ikonet i header-rækken indtil
  // 4/12-2026, hvor indgangen flyttede i «⋯»-menuen — tallet følger med og
  // står nu i menupunktets tekst, så informationen ikke forsvandt med ikonet.
  const [koerendeJobs, setKoerendeJobs] = useState(0)
  const [changesOpen, setChangesOpen, changesMounted] = useDockPanel('changes', toolsColumn)
  // Jarvis' browser. Den kom med i chat-fladen 21/9 og blev glemt her —
  // samme hoejre-stak, samme plads i raekken, saa de to flader ikke skilles ad.
  const [browserOpen, setBrowserOpen, browserMounted] = useDockPanel('browser', toolsColumn)
  // Jarvis' desktop (5/11-2026). Bygget til chat-fladen og glemt her — samme
  // fejl som browseren 21/9: samme stak, samme plads i rækken.
  const [desktopOpen, setDesktopOpen, desktopMounted] = useDockPanel('desktop', toolsColumn)
  // 3/10-2026: artifact, plan og pr — de tre sidste paneler. De blev afvist
  // statisk i `IKKE_I_DESK`, men komponenterne fandtes hele tiden.
  const [artifactsOpen, setArtifactsOpen, artifactsMounted] = useDockPanel('artifacts', toolsColumn)
  const [plansOpen, setPlansOpen, plansMounted] = useDockPanel('plans', toolsColumn)
  const [prOpen, setPrOpen, prMounted] = useDockPanel('pr', toolsColumn)
  const [agentsOpen, setAgentsOpen, agentsMounted] = useDockPanel('agents', toolsColumn)
  const [usagesOpen, setUsagesOpen, usagesMounted] = useDockPanel('usages', toolsColumn)
  // Sideopgaver (8/10-2026) — samme rude som i chatten, samme grund: Bjørn
  // havde intet sted at se dem, og krydset i kortet afskrev dem permanent.
  const [sideOpgaveOpen, setSideOpgaveOpen, sideOpgaveMounted] = useDockPanel('sideopgaver', toolsColumn)
  // Bumpes naar en opgave er oprettet, saa panelet henter igen MED DET SAMME i
  // stedet for at vente paa sin 8-sekunders poll. Feedback paa en handling man
  // lige har gjort skal ikke komme fra en timer.
  const [sideOpgaveRefresh, setSideOpgaveRefresh] = useState(0)
  const [aendredeFiler, setAendredeFiler] = useState(0)
  const [fokusFil, setFokusFil] = useState('')
  const [fuldRude, setFuldRude] = useState<'' | 'env' | 'terminal' | 'files' | 'changes' | 'jobs' | 'browser' | 'desktop' | 'sideopgaver'>('')

  return {
    toolsColumn, envColumn, filesOpen, setFilesOpen, filesMounted, terminalOpen, setTerminalOpen,
    terminalMounted, highlightPath, setHighlightPath, setEnvManual, envMounted, envOpen,
    jobsOpen, setJobsOpen, jobsMounted, koerendeJobs, setKoerendeJobs, changesOpen,
    setChangesOpen, changesMounted, browserOpen, setBrowserOpen, browserMounted, desktopOpen,
    setDesktopOpen, desktopMounted, artifactsOpen, setArtifactsOpen, artifactsMounted,
    plansOpen, setPlansOpen, plansMounted, prOpen, setPrOpen, prMounted, agentsOpen,
    setAgentsOpen, agentsMounted, usagesOpen, setUsagesOpen, usagesMounted, sideOpgaveOpen,
    setSideOpgaveOpen, sideOpgaveMounted, sideOpgaveRefresh, setSideOpgaveRefresh,
    aendredeFiler, setAendredeFiler, fokusFil, setFokusFil, fuldRude, setFuldRude,
  }
}

type CodeDock = ReturnType<typeof useCodeDock>

export function CodePanelButtons({ dock }: { dock: CodeDock }) {
  const {
    envColumn, filesOpen, setFilesOpen, terminalOpen, setTerminalOpen, setEnvManual,
    envOpen, changesOpen, setChangesOpen, browserOpen, setBrowserOpen, aendredeFiler,
  } = dock
  return (
    <>
      <button
        type="button"
        className={`panel-toggle ${envOpen ? 'active' : ''}`}
        aria-label="Vis/skjul miljø-felt" title="Miljø"
        onClick={() => { envColumn.show(); setEnvManual(!envOpen) }}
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
    </>
  )
}

interface ToolContext {
  browserDraft?: ComponentProps<typeof JarvisBrowserPanel>['browserDraft']
  file?: CodeFile
  config: ComponentProps<typeof TerminalPanel>['config'] | undefined
  kind: 'workstation' | 'container'
  effRoot: string
  ready: boolean
  wsPath: string
  isOwner: boolean
  sessionId: string | null
  tools: ComponentProps<typeof UsagesPanel>['tools']
  panel: ReturnType<typeof usePanel>
}

export function buildCodeTools(dock: CodeDock, context: ToolContext) {
  const { config, kind, effRoot, ready, wsPath, isOwner, sessionId, tools, panel } = context
  const {
    setFilesOpen, filesMounted, setTerminalOpen, terminalMounted, highlightPath, setHighlightPath,
    setJobsOpen, jobsMounted, setKoerendeJobs, setChangesOpen, changesMounted, browserOpen,
    setBrowserOpen, browserMounted, desktopOpen, setDesktopOpen, desktopMounted, setArtifactsOpen,
    artifactsMounted, setPlansOpen, plansMounted, setPrOpen, prMounted, setAgentsOpen,
    agentsMounted, setUsagesOpen, usagesMounted, setSideOpgaveOpen, sideOpgaveMounted,
    sideOpgaveRefresh, setAendredeFiler, fokusFil, fuldRude, setFuldRude,
  } = dock
  const toolPanels: DockToolPanel[] = []
  if (config && terminalMounted && ready) {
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
  if (config && filesMounted && ready) {
    toolPanels.push({
      id: 'files',
      node: (
        <FilesPanel
          key={JSON.stringify([kind, effRoot, sessionId, !!context.file])}
          config={config}
          kind={kind}
          root={effRoot}
          highlightPath={highlightPath || undefined}
          fileRequest={context.file}
          fuld={fuldRude === 'files'}
          onFuld={(f) => setFuldRude(f ? 'files' : '')}
          onOpenTerminal={() => setTerminalOpen(true)}
          onClose={() => { setFilesOpen(false); setFuldRude((v) => v === 'files' ? '' : v) }}
        />
      ),
    })
  }
  if (config && changesMounted) {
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
  if (config && browserMounted) {
    toolPanels.push({
      id: 'browser',
      node: (
        <JarvisBrowserPanel
          browserDraft={context.browserDraft}
          config={config}
          aaben={browserOpen && (!fuldRude || fuldRude === 'browser')}
          fuld={fuldRude === 'browser'}
          onFuld={(f) => setFuldRude(f ? 'browser' : '')}
          onClose={() => { setBrowserOpen(false); setFuldRude((v) => v === 'browser' ? '' : v) }}
        />
      ),
    })
  }
  if (config && jobsMounted) {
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
  if (config && desktopMounted) {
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
  if (config && sideOpgaveMounted) {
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
  if (artifactsMounted) {
    toolPanels.push({
      id: 'artifacts',
      node: <ArtifactsPanel onClose={() => setArtifactsOpen(false)} />,
    })
  }
  if (config && plansMounted) {
    toolPanels.push({
      id: 'plans',
      node: <PlansPanel config={config} onClose={() => setPlansOpen(false)} />,
    })
  }
  if (config && prMounted) {
    toolPanels.push({
      id: 'pr',
      node: <PrPanel config={config} onClose={() => setPrOpen(false)} />,
    })
  }
  if (config && agentsMounted) {
    toolPanels.push({
      id: 'agents',
      node: <AgentPanel config={config} canMessage={isOwner} onClose={() => setAgentsOpen(false)} />,
    })
  }
  if (usagesMounted) {
    toolPanels.push({
      id: 'usages',
      node: (
        <UsagesPanel
          tools={tools}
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

  return toolPanels
}
