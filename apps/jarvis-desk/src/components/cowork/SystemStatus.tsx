import { useEffect, useState } from 'react'
import type { ApiConfig } from '../../lib/api'
import { CategoryPage, CategorySection } from './CategoryPage'
import { JarvisMind } from './JarvisMind'
import { Kontinuitet } from './Kontinuitet'
import { MatrixKarakterer } from './MatrixKarakterer'
import { CentralBadge } from '../shell/CentralBadge'
import { HooksSection } from '../settings/HooksSection'
import { PromptManifest } from './missioncontrol/PromptManifest'
import { SystemOverview } from './SystemOverview'

type Section = 'overview' | 'central' | 'kontinuitet' | 'jarvisMind' | 'toolHooks' | 'matrixKarakterer' | 'promptManifest'
const sections: { id: Section; label: string; description: string }[] = [
  { id: 'overview', label: 'Overblik', description: 'Vælg et område for at se dets tilstand.' },
  { id: 'central', label: 'Central', description: 'Centralens tilstand.' },
  { id: 'kontinuitet', label: 'Kontinuitet', description: 'Kontinuitet mellem samtaler: kilder, huller, løfter og jobbet.' },
  { id: 'jarvisMind', label: 'Jarvis Mind', description: 'Jarvis’ indre og de eksisterende områder.' },
  { id: 'toolHooks', label: 'Tool-hooks og sandbox', description: 'Regler, dækning og hændelser.' },
  { id: 'matrixKarakterer', label: 'Matrix-karakterer', description: 'Funktion, seneste kørsel og udfald.' },
  { id: 'promptManifest', label: 'Prompt-lager', description: 'Sektioner, ture og modelrunder.' },
]
export function SystemStatus({ config, isOwner, initialSection }: { config?: ApiConfig; isOwner: boolean; initialSection?: string }) {
  const initial = sections.find(s => s.id === initialSection)?.id ?? 'overview'
  const [section, setSection] = useState<Section>(initial)
  const [advanced, setAdvanced] = useState(false)
  useEffect(() => { setSection(sections.find(s => s.id === initialSection)?.id ?? 'overview') }, [initialSection])
  const selected = sections.find(s => s.id === section)!
  return <CategoryPage title="Systemstatus" description="Teknisk tilstand og indsigt i Jarvis' drift." wide
    action={<div className="system-status-mode" aria-label="Visning"><button type="button" aria-pressed={!advanced} onClick={() => setAdvanced(false)}>Enkel</button><button type="button" aria-pressed={advanced} onClick={() => setAdvanced(true)}>Avanceret</button></div>}>
    <div className="system-status-layout">
      <nav className="system-status-nav" aria-label="Systemstatus områder">{sections.map(s => <button key={s.id} type="button" aria-current={section === s.id ? 'page' : undefined} onClick={() => setSection(s.id)}>{s.label}</button>)}</nav>
      <div className="system-status-content">
        {section === 'overview' ? <>
          <SystemOverview config={config} />
          <p className="system-status-description">Åbn et område for oplysninger og detaljer. Status hentes fra de enkelte kilder.</p>
          <div className="system-status-overview">{sections.slice(1).map(s => <button key={s.id} type="button" onClick={() => setSection(s.id)}><strong>{s.label}</strong><span>{s.description}</span></button>)}</div>
        </> : <CategorySection id={selected.id} title={selected.label} description={selected.description}>
          {section === 'central' && <CentralBadge config={config} isOwner={isOwner} />}
          {section === 'kontinuitet' && <Kontinuitet config={config} />}
          {section === 'jarvisMind' && <JarvisMind config={config} advanced={advanced} />}
          {section === 'toolHooks' && <HooksSection config={config} mode="observe" />}
          {section === 'matrixKarakterer' && <MatrixKarakterer config={config} />}
          {section === 'promptManifest' && <PromptManifest config={config} />}
        </CategorySection>}
      </div>
    </div>
  </CategoryPage>
}
