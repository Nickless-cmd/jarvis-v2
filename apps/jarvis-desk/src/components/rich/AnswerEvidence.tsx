import { useId, useState } from 'react'
import { FileDiff, ListChecks } from 'lucide-react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { diffFraResultat } from '../../lib/diffStat'
import { DiffView } from './DiffView'
import './answerEvidence.css'

type RunLog = { id: string; exit: number; text: string }
type Change = { id: string; path: string; oldText: string; newText: string }

// Only a direct runner in a recorded call. Never interpret assistant prose,
// execute a command, or infer a suite verdict from an exit code.
function directRunner(value: unknown) {
  if (typeof value !== 'string' || /[;&|<>$\x60\n\r]/.test(value)) return false
  const args = value.trim().split(/\s+/)
  const program = args[0]?.split('/').pop() ?? ''
  return ['pytest', 'vitest', 'jest'].includes(program)
    || (['python', 'python3'].includes(program) && args[1] === '-m' && args[2] === 'pytest')
    || (['npm', 'pnpm', 'yarn', 'cargo', 'go'].includes(program) && args[1] === 'test')
    || (program === 'npx' && ['vitest', 'jest'].includes(args[1] ?? ''))
}

function collect(blocks: ContentBlock[]) {
  const tests: RunLog[] = [], changes: Change[] = []
  const seen = new Set<string>()
  for (const b of blocks) {
    if (b.type !== 'tool_use' || !b.id || seen.has(b.id) || b.status !== 'done'
      || b.resultAfkortet || !b.input || typeof b.result !== 'string'
      || !b.result || b.result.length > 65536) continue
    const test = (b.name === 'bash' || b.name === 'operator_bash') && directRunner(b.input.command)
    if (!test && b.name !== 'edit_file' && b.name !== 'operator_edit_file') continue
    let report: Record<string, unknown>
    try { report = JSON.parse(b.result) } catch { continue }
    if (!report || report.status !== 'ok' || report.error || report.timed_out) continue
    if (test) {
      if (typeof report.exit_code !== 'number' || !Number.isInteger(report.exit_code) || typeof report.text !== 'string' || !report.text.trim()
        || report.text === '[no output]') continue
      tests.push({ id: b.id, exit: report.exit_code, text: report.text })
    } else {
      const counts = diffFraResultat(report)
      const path = b.input.path ?? b.input.file_path
      const oldText = b.input.old_text ?? b.input.old_string
      const newText = b.input.new_text ?? b.input.new_string
      if (!counts || counts.add + counts.del <= 0 || report.replacements !== 1
        || typeof path !== 'string' || !path || typeof report.path !== 'string'
        || !(path === report.path || (!path.startsWith('/') && report.path.endsWith('/' + path)))
        || typeof oldText !== 'string' || typeof newText !== 'string' || oldText === newText) continue
      changes.push({ id: b.id, path: report.path, oldText, newText })
    }
    seen.add(b.id)
  }
  return { tests, changes }
}

export function AnswerEvidence({ blocks, fresh }: { blocks: ContentBlock[]; fresh: boolean }) {
  const [detail, setDetail] = useState<'test' | 'diff' | null>(null)
  const id = useId()
  const [animate] = useState(fresh)
  const { tests, changes } = collect(blocks)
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
      {detail === 'test' ? tests.map(t => <div key={t.id}>
        <strong>Testlog · {t.id} · exit {t.exit}</strong><pre>{t.text}</pre>
      </div>) : changes.map(c => <DiffView key={c.id} filename={c.path} oldText={c.oldText} newText={c.newText} />)}
    </div>}
  </section>
}
