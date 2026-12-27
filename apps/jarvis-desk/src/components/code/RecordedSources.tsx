import { useContext, useState } from 'react'
import { ChevronRight, Code2, FileDiff, FileText, ListChecks, MessageSquare, Paperclip } from 'lucide-react'
import { ArtifactNavigation } from '../../contexts/ArtifactNavigation'
import type { PlanDraft } from '../../hooks/usePlanDraft'
import type { InspectorTarget } from '../../lib/inspectorTargets'
import type { RecordedSource } from '../../lib/recordedSources'
import { DiffView } from '../rich/DiffView'
import { FileLines } from './WorkPlan'
import './recordedSources.css'

const when = new Intl.DateTimeFormat('da-DK', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export function SourceOrigin({ message, at, run }: { message?: string; at?: string; run?: string }) {
  const jump = useContext(ArtifactNavigation)?.goToMessage
  if (!message) return null
  const label = at && Number.isFinite(Date.parse(at)) ? when.format(new Date(at)) : 'Se besked'
  const title = 'Gå til besked ' + message + (run ? ' · tur ' + run : '')
  return jump ? <button className="source-origin" type="button" onClick={() => jump(message)}
    title={title} aria-label={title}><MessageSquare size={12} />{label}</button> : <small>{label}</small>
}

function description(item: RecordedSource['item']) {
  switch (item.kind) {
    case 'read': return { Icon: FileText, label: item.file.path.split('/').pop() + ' · L' + item.file.first + '–' + (item.file.first + item.file.lines.length - 1) }
    case 'change': return { Icon: FileDiff, label: 'Diff · ' + item.change.path.split('/').pop() }
    case 'test': return { Icon: ListChecks, label: 'Testlog · exit ' + item.log.exit }
    case 'attachment': return { Icon: Paperclip, label: item.file.navn }
    case 'code': return { Icon: Code2, label: item.artifact.title }
  }
}

type Actions = { draft?: PlanDraft; open?: (target: InspectorTarget) => void }

function Detail({ row: { item, message, run }, draft, open }: Actions & { row: RecordedSource }) {
  switch (item.kind) {
    case 'test': return <><small>Kald {item.log.id}</small><pre>{item.log.text}</pre></>
    case 'change': return <><small>Kald {item.change.id}</small>
      <DiffView filename={item.change.path} oldText={item.change.oldText} newText={item.change.newText} /></>
    case 'read': return draft?.key && run
      ? <FileLines run={run} draft={draft} call={{ id: item.call, name: 'read_file', message, status: 'done', file: item.file }} />
      : <><small>{item.file.path}</small><pre>{item.file.lines.join('\n')}</pre></>
    case 'code': return open ? <button type="button" className="work-row"
      onClick={() => open({ type: 'artifact', artifact: item.artifact })}>Vis kode</button>
      : <pre>{item.artifact.content}</pre>
    case 'attachment': return open ? <button type="button" className="work-row"
      onClick={() => open({ type: 'file', file: item.file })}>Vis {item.file.navn}</button>
      : <small>Filvisningen er ikke tilgængelig</small>
  }
}

// Mount expensive previews only on demand. A new run never retargets the
// existing selection merely because it has the same path or call ID.
export function RecordedSources({ records, draft, open }: Actions & { records: RecordedSource[] }) {
  const [limit, setLimit] = useState(6)
  const [selected, select] = useState('')
  const index = records.findIndex(r => r.key === selected)
  const end = Math.max(limit, index + 1)
  return <div className="work-plan source-records">
    {records.slice(0, end).map(row => {
      const { Icon, label } = description(row.item)
      const expanded = row.key === selected
      return <div className="source-record" key={row.key}>
        <button className="work-row" type="button" aria-expanded={expanded} title={label}
          onClick={() => select(expanded ? '' : row.key)}>
          <Icon size={14} /><span>{label}</span><ChevronRight size={13} />
        </button>
        <SourceOrigin message={row.message} run={row.run} at={row.at} />
        {expanded && <div className="source-detail">
          <Detail row={row} open={open} draft={draft} />
        </div>}
      </div>
    })}
    {selected && index < 0 && <div role="status">Kilden er ikke længere tilgængelig.</div>}
    {records.length > end && <button className="work-row" type="button"
      onClick={() => setLimit(end + 12)}>Vis flere · {records.length - end} tilbage</button>}
  </div>
}
