import { SearchTaskAgent } from './SearchTaskAgent'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { taskStatusLabels as labels } from '../lib/taskStatusLabels'
import { SideOpgaveDetalje } from './code/SideOpgaveDetalje'
import { LibrarySources } from './LibrarySources'
import { ArrowLeft, Check, ChevronRight, FileCode2, Images, ListChecks } from 'lucide-react'
import type { ChatSession } from '../lib/apiTypes'
import type { ApiConfig } from '../lib/api'
import { hentArtefakter, laesKodeMappe, type Artefakt, type MappeValg } from '../lib/artefakter'
import { getAlleSideTasks, type SideTask } from '../lib/sideTasksApi'

export interface IndexActions {
  close?: () => void
  artifact: (target: MappeValg & { path: string }) => void
  gallery: () => void
  session: (id: string) => void
  recent?: readonly ChatSession[]
  sessionIds: Set<string>
}

export type SearchPage = 'sessions' | 'tasks' | 'library'

// Only the state-specific source counts. An initial finding is never proof of completion.
function taskProgress(t: SideTask) {
  switch (t.status) {
    case 'completed': return { label: 'Bevis', text: t.bevis }
    case 'dismissed': return { label: 'Afvist fordi', text: t.dismiss_reason }
    case 'running':
    case 'activated': return { label: 'Aktuelt trin', text: t.current_step }
    case 'blocked':
    case 'failed':
    case 'paused': return { label: 'Årsag', text: t.state_reason }
    default: return undefined
  }
}

function TaskConversation({ actions, id, work = false }: {
  actions: IndexActions
  id?: string
  work?: boolean
}) {
  if (!id || !actions.sessionIds.has(id)) return null
  const title = actions.recent?.find(session => session.id === id)?.title.trim()
  const label = work ? 'Åbn arbejdssamtalen' : 'Åbn samtalen'
  return <button type="button" className="index-link search-task-conversation" onClick={() => actions.session(id)}>
    <span>
      {title ? <><small>{work ? 'Arbejdssamtale' : 'Tilknyttet samtale'}</small><strong>{title}</strong></> : label}
    </span>
    <ChevronRight size={16} aria-hidden="true" />
  </button>
}

const PREVIEW_SIZE = 6
export function SearchIndexes({ page, config, query, actions, includeTasks, children, emptySessions, onShowTasks }: {
  includeTasks: boolean
  children: ReactNode
  emptySessions: boolean
  onShowTasks: () => void
  page: SearchPage
  config: ApiConfig
  query: string
  actions: IndexActions
}) {
  const [tasks, setTasks] = useState<SideTask[]>()
  const [files, setFiles] = useState<Artefakt[]>()
  const [selection, select] = useState<{ id: string; receipt?: SideTask; source?: ApiConfig }>()
  const selected = selection?.id
  const [error, setError] = useState(false)
  const [folder] = useState(laesKodeMappe)
  const [status, setStatus] = useState('')
  const [detail, setDetail] = useState<'view' | 'complete'>()
  const [revision, refresh] = useState(0)
  const filter = useRef<HTMLSelectElement>(null)
  const back = useRef<HTMLButtonElement>(null)
  const previous = useRef<HTMLButtonElement | null>(null)

  const mixed = page === 'sessions'
  const library = page === 'library'
  useEffect(() => {
    if (!library && !includeTasks) return
    let current = true
    setError(false)
    if (!library) {
      getAlleSideTasks(config).then(rows => { if (current) setTasks(rows) })
        .catch(() => { if (current) setError(true) })
    } else {
      hentArtefakter(config, folder.root).then(data => {
        if (!current) return
        if (!data.ok) setError(true)
        else setFiles(data.artifacts)
      }).catch(() => { if (current) setError(true) })
    }
    return () => { current = false }
  }, [config, folder, library, includeTasks, revision])
  useEffect(() => {
    previous.current = null
    if (page === 'sessions') setStatus('')
    select(undefined)
    setDetail(undefined)
  }, [query, page])
  useEffect(() => {
    if (selected) back.current?.focus()
    else if (previous.current) {
      if (previous.current.isConnected) previous.current.focus({ preventScroll: true })
      else filter.current?.focus()
      previous.current = null
    }
  }, [selected])

  const q = query.trim().toLocaleLowerCase()
  const matches = (text: string) => text.toLocaleLowerCase().includes(q)
  // The server drops closed tasks outside its recent history. Keep only the open detail's receipt.
  const task = tasks?.find(t => t.side_task_id === selected) ??
    (selection?.source === config ? selection.receipt : undefined)
  const taskIsClosed = task?.status === 'completed' || task?.status === 'dismissed'
  useEffect(() => {
    if (!detail && taskIsClosed) back.current?.focus()
  }, [detail, taskIsClosed])

  const workSession = task?.arbejds_session
  const progress = task && taskProgress(task)
  const statuses = new Set(tasks?.map(t => t.status))
  // The list also holds stale titles during a scope change. Only index navigable sessions.
  const titles = new Map<string, string>()
  if (q && tasks) {
    for (const s of actions.recent ?? []) {
      if (actions.sessionIds.has(s.id) && s.title.trim()) titles.set(s.id, s.title.trim())
    }
  }
  const taskHits = mixed && !q ? undefined : tasks?.flatMap(t => {
    if (!mixed && status) {
      const open = t.status !== 'completed' && t.status !== 'dismissed'
      if (status === 'open' ? !open : t.status !== status) return []
    }
    const progress = taskProgress(t)
    let snippet = t.tldr || t.side_task_id
    if (q && progress?.text && matches(progress.text)) {
      snippet = progress.label + ' · ' + progress.text
    } else if (q && !matches([t.title, t.tldr, t.side_task_id, t.prompt].join(' '))) {
      const origin = titles.get(t.session_id)
      const work = t.arbejds_session && titles.get(t.arbejds_session)
      if (origin && matches(origin)) snippet = 'Tilknyttet samtale · ' + origin
      else if (work && matches(work)) snippet = 'Arbejdssamtale · ' + work
      else return []
    }
    return [{ task: t, snippet }]
  })
  const fileHits = files?.filter(f => matches([f.rel, f.session_title].join(' ')))
  const rows = library ? fileHits : taskHits
  const preview = mixed ? taskHits?.slice(0, PREVIEW_SIZE) : taskHits
  return <>
    {task && <div className="search-results search-task" onKeyDown={event => {
      if (!detail && event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); select(undefined) }
    }}>
      <button ref={back} type="button" className="index-link" onClick={() => select(undefined)}>
        <ArrowLeft size={15} /> {mixed ? 'Tilbage til søgeresultater' : 'Tilbage til opgaver'}
      </button>
      <h3>{task.title}</h3>
      <section aria-label="Opgavestatus" className="search-task-progress">
        <strong>{labels[task.status] ?? task.status}</strong>
        {task.lukket_af && taskIsClosed &&
          <span> · {task.lukket_af}</span>}
        {progress?.text && <p><b>{progress.label}</b> {progress.text}</p>}
      </section>
      <TaskConversation actions={actions} id={task.session_id} />
      {workSession !== task.session_id && <TaskConversation actions={actions} id={workSession} work />}
      {task.agent_id && task.assignment_id && <SearchTaskAgent config={config}
        agent={task.agent_id} assignment={task.assignment_id} run={task.arbejds_run_id} />}
      {!taskIsClosed &&
        <button type="button" className="index-link" onClick={() => setDetail('complete')}>
          <Check size={16} aria-hidden="true" /> Markér færdig
        </button>}
      <button type="button" className="index-link" onClick={() => setDetail('view')}>Vis opgavedetaljer</button>
      {detail && <SideOpgaveDetalje opgave={task} config={config}
        kunLukning={detail === 'complete' ? 'completed' : undefined}
        onClose={() => setDetail(undefined)} onAendret={closed => {
          if (closed) {
            select(current => current?.id === closed.side_task_id ? { ...current, receipt: closed, source: config } : current)
            setTasks(rows => rows?.map(row => row.side_task_id === closed.side_task_id ? closed : row))
          }
          refresh(n => n + 1)
        }} />}
      <p>{task.prompt || task.tldr}</p>
    </div>}
    <div className="search-results" hidden={!!task}>
      {children}
      {mixed && q && !!taskHits?.length && <div className="search-gruppe">Opgaver</div>}
      {!mixed && tasks && taskHits && !error && <div className="search-task-filter">
        <select ref={filter} value={status} aria-label="Opgavestatus" onChange={event => setStatus(event.target.value)}>
          <option value="">Alle statusser</option>
          <option value="open">Uafsluttede</option>
          {Object.entries(labels).filter(([id]) => id === status || statuses.has(id as SideTask['status']))
            .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
        <span role="status">{taskHits.length} af {tasks.length} opgaver</span>
      </div>}
      {page === 'library' && <>
        <button type="button" className="index-link" onClick={actions.gallery}><Images size={15}/> Billeder</button>
        {actions.close && <LibrarySources query={query} close={actions.close} />}
        <div className="search-gruppe">Artefakter i {folder.root}</div>
      </>}
      {(!mixed || q) && error && <div role="alert" className="search-empty">
        {mixed ? 'Opgaver kunne ikke hentes.' : 'Listen kunne ikke hentes.'}
        <button type="button" className="index-link" onClick={() => refresh(n => n + 1)}>Prøv igen</button>
      </div>}
      {!error && !rows && (!mixed || (q && includeTasks)) &&
        <div role="status" className="search-empty">{mixed ? 'Henter opgaver…' : 'Henter…'}</div>}
      {!error && rows?.length === 0 && (!mixed || emptySessions) &&
        <div className="search-empty">{library ? 'Ingen match blandt artefakter.' : 'Ingen match.'}</div>}
      {preview?.map(({ task: t, snippet }) => <button key={t.side_task_id} type="button" className="search-hit" onClick={e => {
        previous.current = e.currentTarget
        select({ id: t.side_task_id })
      }}>
        <span className="search-task-heading">
          <ListChecks size={14} />
          <span className="search-hit-title">{t.title}</span>
          <span className="search-task-status">{labels[t.status] ?? t.status}</span>
        </span>
        <span className="search-hit-snippet">{snippet}</span>
      </button>)}
      {mixed && taskHits && taskHits.length > PREVIEW_SIZE &&
        <button type="button" className="index-link" onClick={onShowTasks}>
          Vis alle {taskHits.length} opgaver <ChevronRight size={15}/>
        </button>}
      {fileHits?.map(f => <button type="button" key={f.path} className="search-hit"
        onClick={() => actions.artifact({ ...folder, path: f.path })}>
        <span className="search-hit-title"><FileCode2 size={14} /> {f.rel}</span>
        {f.session_title && <span className="search-hit-snippet">{f.session_title}</span>}
      </button>)}
    </div>
  </>
}
