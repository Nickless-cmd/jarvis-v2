import { ChevronDown, ChevronRight, CirclePause, CirclePlay, Clock, LoaderCircle } from 'lucide-react'
import { rutineTitel } from '../../lib/routinesApi'
import type { useEnvironmentRoutines } from './useEnvironmentRoutines'
import './environmentRoutines.css'

export function EnvironmentRoutines({ data, open, toggle, nextInText, onOpenRoutine }: {
  onOpenRoutine?: (id: string) => void
  data: NonNullable<ReturnType<typeof useEnvironmentRoutines>>
  open: boolean
  toggle: () => void
  nextInText: (date: string) => string
}) {
  const { rows, pending, error } = data
  return (
    <section className="miljoe-sec">
      <button type="button" className="miljoe-sec-toggle" aria-expanded={open} onClick={toggle}>
        <span className="miljoe-navn">Rutiner</span>
        {open ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
          : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
        {!open && rows.length > 0 && <span className="miljoe-vaerdi">{rows.length}</span>}
        {error && <span className="miljoe-fejl">Tjek status</span>}
      </button>
      {open && <div className="miljoe-task-body">
        {error && <div role="status" className="miljoe-muted">
          {error}{' '}
          <button type="button" className="miljoe-show-more" onClick={data.refresh}>Opdatér rutiner</button>
        </div>}
        {rows.length > 0 && <ul className="miljoe-task-list">
          {rows.map(r => {
            const title = rutineTitel(r)
            const paused = r.status === 'paused'
            const next = r.trigger_config?.next_run_at
            const Icon = pending === r.routine_id ? LoaderCircle : paused ? CirclePlay : CirclePause
            return (
              <li key={r.routine_id} className="miljoe-task-row">
                <Clock size={14} className="miljoe-row-icon" aria-hidden="true" />
                {onOpenRoutine
                  ? <button type="button" className="miljoe-task-title miljoe-rutine-link"
                      aria-label={`Åbn rutinen ${title}`} title={r.instruction || title}
                      disabled={!!pending || !!error} onClick={() => onOpenRoutine(r.routine_id)}>
                      {title}
                    </button>
                  : <span className="miljoe-task-title" title={r.instruction || title}>{title}</span>}
                <span className="miljoe-task-alder">
                  {paused ? 'På pause' : typeof next === 'string' ? nextInText(next) : ''}
                </span>
                <button type="button" className="miljoe-task-mere miljoe-rutine-knap"
                  aria-label={`${paused ? 'Genoptag' : 'Pause'} ${title}`}
                  title={paused ? 'Genoptag' : 'Sæt på pause'}
                  disabled={!!pending || !!error}
                  onClick={() => data.change(r)}>
                  <Icon size={15} aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>}
      </div>}
    </section>
  )
}
