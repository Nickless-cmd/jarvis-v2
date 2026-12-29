import { evidenceKey, roundNote } from '../../lib/evidenceIdentity'
import { useId, useState } from 'react'
import { FileDiff, ListChecks } from 'lucide-react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { collectAnswerProof } from '../../lib/answerProof'
import { DiffView } from './DiffView'
import { TestReport } from './TestReport'
import './answerEvidence.css'

export function AnswerEvidence({ blocks, fresh }: { blocks: ContentBlock[]; fresh: boolean }) {
  const [detail, setDetail] = useState<'test' | 'diff' | null>(null)
  const id = useId()
  const [animate] = useState(fresh)
  const { tests, changes } = collectAnswerProof(blocks)
  if (!tests.length && !changes.length) return null
  const showing = detail === 'test' ? tests.length > 0 : detail === 'diff' && changes.length > 0
  return <section className={'answer-evidence' + (animate ? ' flade-ankomst' : '')}
    aria-label="Dokumentation for dette svar" onKeyDown={e => {
      if (e.key === 'Escape' && showing) {
        e.stopPropagation()
        e.currentTarget.querySelector<HTMLButtonElement>('button[aria-expanded=true]')?.focus()
        setDetail(null)
      }
    }}>
    {tests.length > 0 && <button type="button" aria-expanded={detail === 'test'}
      aria-controls={showing ? id : undefined} onClick={() => setDetail(d => d === 'test' ? null : 'test')}>
      <ListChecks size={14} /> Se tests</button>}
    {changes.length > 0 && <button type="button" aria-expanded={detail === 'diff'}
      aria-controls={showing ? id : undefined} onClick={() => setDetail(d => d === 'diff' ? null : 'diff')}>
      <FileDiff size={14} /> Gennemgå diff</button>}
    {showing && <div id={id} className="answer-proof" tabIndex={0}>
      {detail === 'test' ? tests.map(t => <TestReport key={evidenceKey(t.id, t.round)} log={t} />)
        : changes.map(c => <DiffView key={evidenceKey(c.id, c.round)} filename={c.path + roundNote(c.round)} oldText={c.oldText} newText={c.newText} />)}
    </div>}
  </section>
}
