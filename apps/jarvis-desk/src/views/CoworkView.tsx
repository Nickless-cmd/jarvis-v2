import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { getCurrentZone, normalizeZone, onZone, emitZone, type Zone } from '../lib/coworkZone'
import { openSettingsModal } from '../lib/settingsModal'
import { useSettings } from '../hooks/useSettings'
import { useCoworkData } from '../hooks/useCoworkData'
import { MissionControlSide } from '../components/cowork/missioncontrol/MissionControlSide'
import { CoworkZones } from '../components/cowork/CoworkZones'
import { CategoryPage, CategorySection } from '../components/cowork/CategoryPage'
import { HouseholdPanel } from '../components/cowork/HouseholdSenses'
import { householdViewer } from '../lib/householdViewer'
import { SystemStatus } from '../components/cowork/SystemStatus'
import { CheapLanePanel } from '../components/cowork/cheaplane/CheapLanePanel'
import { AgentPoolPanel } from '../components/cowork/agentpool/AgentPoolPanel'
import { ProvidersPanel } from '../components/cowork/providers/ProvidersPanel'
import { WorkspaceSection } from '../components/settings/WorkspaceSection'
import { WorkbenchSection } from '../components/settings/WorkbenchSection'
import { SideOpgavePanel } from '../components/cowork/SideOpgavePanel'
import { ExternalWorkforcePanel } from '../components/cowork/ExternalWorkforcePanel'
import { NotifikationerPanel } from '../components/cowork/NotifikationerPanel'
import { RoutinesView } from '../views/RoutinesView'
import type { Routine } from '../lib/routinesApi'

/** Arbejde-fladen: udelukkende operationelle arbejdshandlinger, drift og
 *  systemobservation. Bruger- og systemindstillinger bor i den selvstændige
 *  `SettingsModal`. */
export function CoworkView({
  role = 'guest', sessionId, currentUserId = '', onEditRoutine,
}: {
  role?: 'owner' | 'partner' | 'member' | 'guest'
  sessionId?: string | null
  /** Rutine-editoren bor i App, ikke her: `rutiner`-zonen genbruger den
   *  eksisterende `RoutinesView`, og dens `onEdit` skal føre til App's
   *  `routine-editor`-flade — ikke en kopi af den. */
  currentUserId?: string
  onEditRoutine?: (routine: Routine | null) => void
}) {
  const { settings, auth, verifiedSession } = useSettings()
  const isOwner = role === 'owner'
  const config = useMemo(() => settings ? { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken } : undefined, [settings?.apiBaseUrl, settings?.authToken])
  const [activeZone, setActiveZone] = useState(getCurrentZone)
  useEffect(() => onZone(setActiveZone), [])
  const { queue, plans, todos, channels, shareGuard, agents, kilder, resolve, resolveShare, refresh } = useCoworkData(config, isOwner, normalizeZone(activeZone) === 'mc')
  const missionControl = (
    <MissionControlSide
      agents={agents}
      kilder={kilder}
      config={config}
      isOwner={isOwner}
      queue={queue}
      onResolveQueue={resolve}
      extras={{ plans, todos, channels, shareGuard, refresh, onResolveShare: resolveShare }}
    />
  )

  const page = (zone: Zone): ReactNode => {
    switch (normalizeZone(zone)) {
      case 'mc': return missionControl

      case 'opgaver': return (
        <CategoryPage
          title="Opgaver"
          description="Alt Jarvis har flagget — åbne som lukkede, med status og bevis."
          wide
        >
          <CategorySection title="Sideopgaver">
            <SideOpgavePanel config={config} />
          </CategorySection>
        </CategoryPage>
      )

      case 'rutiner': return config ? (
        <CategoryPage
          title="Rutiner"
          description="Dit arbejde, der kan køre af sig selv — med kørsler, plan og adgang."
          wide
          className="category-page--workspace-wide"
        >
          <div className="cowork-rutiner">
            <RoutinesView
              config={config}
              currentUserId={currentUserId}
              role={role}
              onClose={() => emitZone('mc')}
              onEdit={(routine) => onEditRoutine?.(routine)}
              onOpenSession={(id) => { void id }}
            />
          </div>
        </CategoryPage>
      ) : null

      case 'notifikationer': return (
        <CategoryPage
          title="Notifikationer"
          description="Alt hvad Jarvis har givet dig besked om — de nyeste øverst, med søgning og filter."
          wide
        >
          <CategorySection title="Historik">
            {config && <NotifikationerPanel config={config} />}
          </CategorySection>
        </CategoryPage>
      )

      case 'agentPool': return isOwner ? (
        <CategoryPage title="Agent" description="Se hvilke agenter der findes, hvad de arbejder på, og hvad deres kørsler koster." wide className="category-page--workspace-wide">
          <AgentPoolPanel config={config} />
        </CategoryPage>
      ) : null

      case 'capacity': return isOwner ? (
        <CategoryPage title="Modeller og kapacitet" description="Følg modeltrafik, ledig kapacitet og de udbydere Jarvis bruger." focusSection={zone} wide>
          <CategorySection id="cheapLane" title="Cheap Lane" description="Fordeling, kapacitet og styring af de billige modelkørsler.">
            <CheapLanePanel config={config} />
          </CategorySection>
          <CategorySection id="providers" title="Udbydere" description="Tilgængelige modeller og forbindelser til dem.">
            <ProvidersPanel config={config} />
          </CategorySection>
        </CategoryPage>
      ) : null

      case 'workspace': return (
        <CategoryPage
          title="Arbejdsområde"
          description="Se dit arbejdsområde, styr lokal adgang og fortryd redigeringer i sessionen."
          action={isOwner ? (
            <button
              type="button"
              className="arbejde-knap"
              onClick={() => openSettingsModal('runtime')}
            >
              Runtime-indstillinger
            </button>
          ) : undefined}
        >
          <CategorySection id="workspace" title="Mapper og filer"><WorkspaceSection config={config} /></CategorySection>
          {isOwner && (
            <CategorySection title="Arbejdskontrol">
              <WorkbenchSection config={config} sessionId={sessionId} visKontakter={false} />
            </CategorySection>
          )}
          {isOwner && (
            <CategorySection id="externalWorkforce" title="External AI Workforce"
              description="Read-only visning af Nexus-projektionen: principaler, leveringsstadier og lineage.">
              <ExternalWorkforcePanel config={config} />
            </CategorySection>
          )}
        </CategoryPage>
      )

      case 'household': {
        const viewer = householdViewer(auth, verifiedSession)
        if (!viewer || !config || viewer.role !== role || currentUserId !== viewer.userId) return null
        return <HouseholdPanel config={config} role={role} session={viewer.session} />
      }

      case 'system': return isOwner ? <SystemStatus config={config} isOwner={isOwner} initialSection={zone} /> : null

      default: return missionControl
    }
  }

  return (
    <div className="coworkview">
      <CoworkZones>{page}</CoworkZones>
    </div>
  )
}
