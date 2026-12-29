import { roundNote } from '../../lib/evidenceIdentity'
import { useContext, useEffect, useRef, useState } from 'react'
import { ChevronRight, Code2, FileDiff, FileText, ListChecks, MessageSquare, Paperclip, ScrollText } from 'lucide-react'
import { TestReport } from '../rich/TestReport'
import type { SourceRequest } from '../../contexts/SourceLibrary'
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

export function sourceDescription(item: RecordedSource['item']) {
  switch (item.kind) {
    case 'journal': return { Icon: ScrollText, label: 'Journal · ' + item.service }
    case 'read': return { Icon: FileText, label: item.file.path.split('/').pop() + ' · L' + item.file.first + '–' + (item.file.first + item.file.lines.length - 1) + roundNote(item.round) }
    case 'change': return { Icon: FileDiff, label: 'Diff · ' + item.change.path.split('/').pop() + roundNote(item.change.round) }
    case 'test': return { Icon: ListChecks, label: 'Testlog · exit ' + item.log.exit + roundNote(item.log.round) }
    case 'attachment': return { Icon: Paperclip, label: item.file.navn }
    case 'code': return { Icon: Code2, label: item.artifact.title }
  }
}

type Actions = { draft?: PlanDraft; open?: (target: InspectorTarget) => void }

function Detail({ row: { item, message, run }, draft, open }: Actions & { row: RecordedSource }) {
  switch (item.kind) {
    case 'journal': return <><small>Uddrag · kald {item.call}</small><pre>{item.text}</pre></>
    case 'test': return <TestReport log={item.log} />
    case 'change': return <><small>Kald {item.change.id}{roundNote(item.change.round)}</small>
      <DiffView filename={item.change.path} oldText={item.change.oldText} newText={item.change.newText} /></>
    case 'read': return draft?.key && run
      ? <FileLines run={run} draft={draft} call={{ id: item.call, round: item.round, name: 'read_file', message, status: 'done', file: item.file }} />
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
export function RecordedSources({ records, draft, open, request }: Actions & {
  records: RecordedSource[]; request?: SourceRequest
}) {
  const [limit, setLimit] = useState(6)
  const [selected, select] = useState('')
  const target = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (request) select(request.key)
  }, [request])
  // Rows outside the first page mount only after selection has committed.
  useEffect(() => {
    if (!request || selected !== request.key) return
    const frame = requestAnimationFrame(() => {
      target.current?.focus({ preventScroll: true })
      target.current?.scrollIntoView?.({ block: 'nearest' })
    })
    return () => cancelAnimationFrame(frame)
  }, [request, selected])
  const index = records.findIndex(r => r.key === selected)
  const end = Math.max(limit, index + 1)
  return <div className="work-plan source-records">
    {records.slice(0, end).map(row => {
      const { Icon, label } = sourceDescription(row.item)
      const expanded = row.key === selected
      return <div className="source-record" key={row.key}>
        <button className="work-row" type="button" aria-expanded={expanded} title={label}
          ref={row.key === request?.key ? target : undefined}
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
