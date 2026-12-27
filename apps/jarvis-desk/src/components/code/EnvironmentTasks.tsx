import { useState, type ReactNode } from 'react'
import type { SideTask } from '../../lib/sideTasksApi'
import './environmentTasks.css'

const labels: Record<SideTask['status'], string> = {
  pending: 'Åben', queued: 'I kø', activated: 'Aktiveret', running: 'Kører',
  paused: 'På pause', blocked: 'Blokeret', failed: 'Fejlet',
  completed: 'Færdig', dismissed: 'Afvist',
}

export function EnvironmentTasks({ tasks, renderRow, onOpenAll, stale }: {
  tasks: SideTask[]
  renderRow: (task: SideTask) => ReactNode
  onOpenAll?: () => void
  stale?: boolean
}) {
  const [all, setAll] = useState(false)
  const [filter, setFilter] = useState('')
  const [status, setStatus] = useState('')
  const statuses = new Set(tasks.map(t => t.status))
  const query = filter.trim().toLocaleLowerCase('da')
  const visible = all ? tasks.filter(t => (!status || status === t.status) &&
    [t.title, t.tldr, t.side_task_id].some(value => value?.toLocaleLowerCase('da').includes(query))) : tasks.slice(0, 5)
  return <>
    {stale && <div role="status" className="miljoe-muted">{tasks.length
      ? 'Forbindelsen er afbrudt. Viser senest kendte opgaver.' : 'Kan ikke hente opgaver.'}</div>}
    {all && <div className="miljoe-filter">
      <input type="search" aria-label="Søg i opgaver" placeholder="Søg i opgaver" value={filter}
        onChange={event => setFilter(event.target.value)} />
      <select aria-label="Opgavestatus" value={status} onChange={event => setStatus(event.target.value)}>
        <option value="">Alle statusser</option>
        {Object.entries(labels).filter(([id]) => id === status || statuses.has(id as SideTask['status']))
          .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select>
      <span role="status">{visible.length} af {tasks.length}</span>
    </div>}
    {visible.length > 0
      ? <ul className="miljoe-task-list">{visible.map(renderRow)}</ul>
      : (!stale || tasks.length > 0) && <div className="miljoe-muted miljoe-tom">
          {tasks.length ? 'Ingen match' : 'Ingen åbne sideopgaver'}
        </div>}
    {(tasks.length > 5 || all) && <button type="button" className="miljoe-show-more"
      aria-expanded={all} onClick={onOpenAll ?? (() => setAll(v => !v))}>
      {all ? 'Vis færre' : 'Vis alle ' + tasks.length}
    </button>}
  </>
}
