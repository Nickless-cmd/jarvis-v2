import { memo, useLayoutEffect, useRef } from 'react'
import { ArrowLeft, Bot, File, FileText, Globe, Table2, Wrench, X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import type { InspectorTarget } from '../../lib/inspectorTargets'
import { lookupTool } from '../../lib/toolRegistry'
import { ArtifactInspectorBody } from './ArtifactPanel'
import { AgentInspector } from './AgentInspector'
import { CanvasPanel } from '../CanvasPanel'
import { DokPreview } from './DokPreview'
import { FilPreview } from './FilPreview'
import { RecordedFileInspector } from './RecordedFileInspector'
import { SourceInspector } from './SourceInspector'
import { ToolInspector } from './ToolInspector'

export interface InspectorPanelProps {
  target: InspectorTarget | null
  trail?: readonly InspectorTarget[]
  page?: number
  config?: ApiConfig
  canGoBack: boolean
  onBack: () => void
  onClose: () => void
  onOpenTarget: (target: InspectorTarget, rememberCurrent?: boolean) => void
}

function meta(target: InspectorTarget | null) {
  if (!target) return { title: 'Panel', Icon: File }
  if (target.type === 'recorded-file') return { title: target.location.path.split('/').pop() + ' · L' + target.location.line, Icon: FileText }
  if (target.type === 'artifact') return { title: target.artifact.title, Icon: target.artifact.kind === 'markdown' ? FileText : File }
  if (target.type === 'agent') return { title: target.agent.role || target.agent.goal || target.agent.agentId, Icon: Bot }
  if (target.type === 'source') return { title: target.source.domaene, Icon: Globe }
  if (target.type === 'file') return { title: target.file.navn, Icon: FileText }
  if (target.type === 'canvas') return { title: target.canvas.titel, Icon: FileText }
  if (target.type === 'dok') return { title: lookupTool(target.dok.vaerktoej).label, Icon: Table2 }
  return { title: lookupTool(target.tool.name).label, Icon: Wrench }
}

// Only these read-only snapshots can stay mounted. Never keep a live agent,
// canvas, file fetch or embedded document running behind another inspector.
const EvidencePage = memo(function EvidencePage({ item, active, onOpenTarget }: {
  item: Extract<InspectorTarget, { type: 'source' | 'tool' }>
  active: boolean
  onOpenTarget: InspectorPanelProps['onOpenTarget']
}) {
  const page = useRef<HTMLDivElement>(null)
  const last = useRef<HTMLElement | null>(null)
  useLayoutEffect(() => {
    if (!active) return
    const body = page.current?.querySelector<HTMLElement>('.inspector-body')
    if (!body) return
    body.tabIndex = -1
    const focus = last.current && body.contains(last.current) ? last.current : body
    focus.focus({ preventScroll: true })
  }, [active])
  return (
    <div ref={page} style={{ display: active ? 'contents' : 'none' }}
      onFocusCapture={event => { last.current = event.target }}>
      {item.type === 'source'
        ? <SourceInspector source={item.source} tool={item.tool}
            onOpenTool={item.tool ? tool => onOpenTarget({ type: 'tool', tool, origin: {
              message: item.source.message, run: item.source.run, at: item.source.at,
            } }, true) : undefined} />
        : <ToolInspector tool={item.tool}
            onOpenSource={source => onOpenTarget({ type: 'source', source: {
              ...source, ...item.origin,
            }, tool: item.tool }, true)} />}
    </div>
  )
})

export function InspectorPanel({
  target, trail = [], page = 0, config, canGoBack, onBack, onClose, onOpenTarget,
}: InspectorPanelProps) {
  const { title, Icon } = meta(target)
  const showBack = canGoBack || (!!target && target.type !== 'artifact')
  return (
    <div className="artifact-panel inspector-panel">
      <div className="artifact-head inspector-head">
        {/* Destinationen er ikke altid Miljoe: fra en kilde aabnet FRA et tool
            gaar den tilbage til tool-resultatet. En skaermlaeser fik foer den
            forkerte destination laest op hver gang. */}
        {showBack && (
          <button type="button" className="artifact-close inspector-back"
                  aria-label={canGoBack ? 'Tilbage' : 'Tilbage til Miljø'} onClick={onBack}>
            <ArrowLeft size={15} />
          </button>
        )}
        <Icon size={14} />
        <span className="artifact-title">{title}</span>
        <button type="button" className="artifact-close" aria-label="Luk panel" onClick={onClose}>
          <X size={15} />
        </button>
      </div>
      {target?.type === 'artifact' && <ArtifactInspectorBody artifact={target.artifact} config={config} />}
      {[...trail, target].map((item, index) => item?.type === 'source' || item?.type === 'tool'
        ? <EvidencePage key={page - trail.length + index} item={item}
            active={index === trail.length} onOpenTarget={onOpenTarget} />
        : null)}
      {target?.type === 'agent' && (config
        ? <AgentInspector config={config} agent={target.agent} canMessage={target.canMessage} />
        : <div className="artifact-body artifact-empty">Agentdetaljen kræver forbindelse til serveren.</div>)}
      {target?.type === 'file' && <FilPreview fil={target.file} config={config} />}
      {target?.type === 'recorded-file' && <RecordedFileInspector key={page} target={target} onBack={onBack} />}
      {target?.type === 'dok' && <DokPreview dok={target.dok} />}
      {target?.type === 'canvas' && <CanvasPanel key={target.canvas.titel} canvas={target.canvas} config={config} />}
      {!target && <div className="artifact-body artifact-empty">Intet at vise endnu.</div>}
    </div>
  )
}
