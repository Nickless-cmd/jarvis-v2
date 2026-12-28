import { useState, type ReactNode } from 'react'
import type { SideTask } from '../../lib/sideTasksApi'
import './environmentTasks.css'

const labels: Record<SideTask['status'], string> = {
  pending: 'Åben', queued: 'I kø', activated: 'Aktiveret', running: 'Kører',
  paused: 'På pause', blocked: 'Blokeret', failed: 'Fejlet',
  completed: 'Færdig', dismissed: 'Afvist',
}

type Props = {
  preferenceScope?: string
  tasks: SideTask[]
  renderRow: (task: SideTask) => ReactNode
  onOpenAll?: () => void
  stale?: boolean
}
type Selection = { all: boolean; filter: string; status: string }

// Keep searches in this tab only. Never persist rows or their server status.
function restore(key?: string): Selection {
  if (key) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) ?? 'null')
      if (typeof saved?.all === 'boolean' && typeof saved.filter === 'string' &&
          typeof saved.status === 'string' && (!saved.status || Object.hasOwn(labels, saved.status))) {
        return { all: saved.all, filter: saved.filter, status: saved.status }
      }
    } catch { /* Missing or invalid tab storage. */ }
  }
  return { all: false, filter: '', status: '' }
}

export function EnvironmentTasks(props: Props) {
  const storageKey = props.preferenceScope && !props.onOpenAll
    ? 'jarvis:env:tasks:1:' + props.preferenceScope : undefined
  return <TaskList key={storageKey} {...props} storageKey={storageKey} />
}

function TaskList({ tasks, renderRow, onOpenAll, stale, storageKey }: Props & { storageKey?: string }) {
  const [selection, select] = useState(() => restore(storageKey))
  const { all, filter, status } = selection
  function change(patch: Partial<Selection>) {
    const next = { ...selection, ...patch }
    select(next)
    if (storageKey) {
      try { sessionStorage.setItem(storageKey, JSON.stringify(next)) } catch { /* Keep in memory. */ }
    }
  }
  const statuses = new Set(tasks.map(t => t.status))
  const query = filter.trim().toLocaleLowerCase('da')
  const visible = all ? tasks.filter(t => (!status || status === t.status) &&
    [t.title, t.tldr, t.side_task_id].some(value => value?.toLocaleLowerCase('da').includes(query))) : tasks.slice(0, 5)
  return <>
    {stale && <div role="status" className="miljoe-muted">{tasks.length
      ? 'Forbindelsen er afbrudt. Viser senest kendte opgaver.' : 'Kan ikke hente opgaver.'}</div>}
    {all && <div className="miljoe-filter">
      <input type="search" aria-label="Søg i opgaver" placeholder="Søg i opgaver" value={filter}
        onChange={event => change({ filter: event.target.value })} />
      <select aria-label="Opgavestatus" value={status} onChange={event => change({ status: event.target.value })}>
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
      aria-expanded={all} onClick={onOpenAll ?? (() => change({ all: !all }))}>
      {all ? 'Vis færre' : 'Vis alle ' + tasks.length}
    </button>}
  </>
}
