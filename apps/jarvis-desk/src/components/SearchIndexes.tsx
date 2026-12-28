import { useEffect, useRef, useState } from 'react'
import { SideOpgaveDetalje } from './code/SideOpgaveDetalje'
import { LibrarySources } from './LibrarySources'
import { ArrowLeft, ChevronRight, FileCode2, Images, ListChecks } from 'lucide-react'
import type { ApiConfig } from '../lib/api'
import { hentArtefakter, laesKodeMappe, type Artefakt, type MappeValg } from '../lib/artefakter'
import { getAlleSideTasks, type SideTask } from '../lib/sideTasksApi'

export interface IndexActions {
  close?: () => void
  artifact: (target: MappeValg & { path: string }) => void
  gallery: () => void
  session: (id: string) => void
  sessionIds: Set<string>
}

export type SearchPage = 'sessions' | 'tasks' | 'library'

// Only fetch the chosen index. Filtering a loaded list never re-reads it.
export function SearchIndexes({ page, config, query, actions }: {
  page: Exclude<SearchPage, 'sessions'>
  config: ApiConfig
  query: string
  actions: IndexActions
}) {
  const [tasks, setTasks] = useState<SideTask[]>()
  const [files, setFiles] = useState<Artefakt[]>()
  const [selected, setSelected] = useState<string>()
  const [error, setError] = useState(false)
  const [folder] = useState(laesKodeMappe)
  const [detail, setDetail] = useState(false)
  const [revision, refresh] = useState(0)
  const back = useRef<HTMLButtonElement>(null)
  const previous = useRef<HTMLButtonElement | null>(null)

  useEffect(() => {
    let current = true
    setError(false)
    if (page === 'tasks') {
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
  }, [config, folder, page, revision])
  useEffect(() => {
    previous.current = null
    setSelected(undefined)
    setDetail(false)
  }, [query])
  useEffect(() => {
    if (selected) back.current?.focus()
    else if (previous.current) {
      previous.current.focus({ preventScroll: true })
      previous.current = null
    }
  }, [selected])

  const q = query.trim().toLocaleLowerCase()
  const matches = (text: string) => text.toLocaleLowerCase().includes(q)
  const task = tasks?.find(t => t.side_task_id === selected)
  const taskHits = tasks?.filter(t => matches([t.title, t.tldr, t.side_task_id, t.prompt].join(' ')))
  const fileHits = files?.filter(f => matches([f.rel, f.session_title].join(' ')))
  const rows = page === 'tasks' ? taskHits : fileHits
  return <>
    {task && <div className="search-results search-task" onKeyDown={event => {
      if (!detail && event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); setSelected(undefined) }
    }}>
      <button ref={back} type="button" className="index-link" onClick={() => setSelected(undefined)}>
        <ArrowLeft size={15} /> Tilbage til opgaver
      </button>
      <h3>{task.title}</h3>
      <button type="button" className="index-link" onClick={() => setDetail(true)}>Vis opgavedetaljer</button>
      {detail && <SideOpgaveDetalje opgave={task} config={config}
        onClose={() => setDetail(false)} onAendret={() => refresh(n => n + 1)} />}
      <p>{task.prompt || task.tldr}</p>
      {actions.sessionIds.has(task.session_id) &&
        <button type="button" className="index-link" onClick={() => actions.session(task.session_id)}>
          Åbn samtalen <ChevronRight size={15} />
        </button>}
    </div>}
    <div className="search-results" hidden={!!task}>
      {page === 'library' && <>
        <button type="button" className="index-link" onClick={actions.gallery}><Images size={15}/> Billeder</button>
        {actions.close && <LibrarySources query={query} close={actions.close} />}
        <div className="search-gruppe">Artefakter i {folder.root}</div>
      </>}
      {error ? <div role="alert" className="search-empty">Listen kunne ikke hentes.</div>
        : !rows ? <div role="status" className="search-empty">Henter…</div>
          : !rows.length && <div className="search-empty">{page === 'library' ? 'Ingen match blandt artefakter.' : 'Ingen match.'}</div>}
      {taskHits?.map(t => <button key={t.side_task_id} type="button" className="search-hit" onClick={e => {
        previous.current = e.currentTarget
        setSelected(t.side_task_id)
      }}>
        <span className="search-hit-title"><ListChecks size={14} /> {t.title}</span>
        <span className="search-hit-snippet">{t.tldr || t.side_task_id}</span>
      </button>)}
      {fileHits?.map(f => <button type="button" key={f.path} className="search-hit"
        onClick={() => actions.artifact({ ...folder, path: f.path })}>
        <span className="search-hit-title"><FileCode2 size={14} /> {f.rel}</span>
        {f.session_title && <span className="search-hit-snippet">{f.session_title}</span>}
      </button>)}
    </div>
  </>
}
