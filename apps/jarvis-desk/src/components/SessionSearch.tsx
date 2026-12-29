import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { grupperAf } from '../lib/sessionGroups'
import { MessageSquare, X } from 'lucide-react'
import { filtrerHandlinger } from '../lib/paletteActions'
import type { ApiConfig } from '../lib/api'
import { searchSessions, type SessionHit } from '../lib/sessionSearchApi'
import { SearchIndexes, type IndexActions, type SearchPage } from './SearchIndexes'
import '../styles/search-navigation.css'

interface SearchProps {
  open: boolean
  config?: ApiConfig
  onSelect: (sessionId: string) => void
  onHit?: (hit: SessionHit) => void
  onClose: () => void
  onNavigate?: (id: string) => void
  erEjer?: boolean
  indexes?: IndexActions
  initial?: SearchPage
}

export function SessionSearch(props: SearchProps) {
  return props.open ? <SearchDialog {...props} /> : null
}

function SearchDialog({ config, onSelect, onHit, onClose, onNavigate, erEjer = false,
  indexes, initial = 'sessions' }: SearchProps) {
  const [page, setPage] = useState<SearchPage>(initial)
  const [includeTasks, setIncludeTasks] = useState(initial === 'tasks')
  const [q, setQ] = useState('')
  const [results, setResults] = useState<{ query: string; hits: SessionHit[]; error?: boolean }>()
  const inputRef = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const query = q.trim()
  const combined = !!indexes && !!config

  useEffect(() => {
    const node = dialog.current
    if (node?.showModal) node.showModal()
    else node?.setAttribute("open", "")
    inputRef.current?.focus()
    return () => node?.close?.()
  }, [])

  useEffect(() => {
    if (!config || !query || page !== 'sessions') return
    let cancelled = false
    const t = setTimeout(() => {
      if (combined) setIncludeTasks(true)
      searchSessions(config, query).then(hits => {
        if (!cancelled) setResults({ query, hits })
      }).catch(() => {
        if (!cancelled) setResults({ query, hits: [], error: true })
      })
    }, 200)
    return () => { cancelled = true; clearTimeout(t) }
  }, [query, page, config, combined])

  const hits = results?.query === query ? results.hits : []
  const pending = !!query && !!config && results?.query !== query
  const pick = (hit: SessionHit) => {
    if (onHit) onHit(hit)
    else onSelect(hit.session_id)
    onClose()
  }
  const gaaTil = (id: string) => { onNavigate?.(id); onClose() }
  const handlinger = onNavigate ? filtrerHandlinger(q, erEjer).slice(0, 6) : []
  const navigateHits = (event: KeyboardEvent<HTMLDialogElement>) => {
    if (event.defaultPrevented || event.nativeEvent.isComposing || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey) return
    const key = event.key
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(key)) return
    const target = event.target
    if (!(target instanceof HTMLElement) || target.closest('dialog') !== event.currentTarget) return
    const input = inputRef.current
    if (!input || (target === input && (key === 'Home' || key === 'End'))) return
    const rows = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>(
      '.search-results:not([hidden]) button.search-hit:enabled',
    ))
    if (!rows.length) return
    const index = rows.findIndex(row => row === target)
    if (index < 0 && target !== input) return
    event.preventDefault()
    if (key === 'Home') rows[0]?.focus()
    else if (key === 'End') rows[rows.length - 1]?.focus()
    else if (key === 'ArrowDown') (rows[index + 1] ?? input).focus()
    else if (target === input) rows[rows.length - 1]?.focus()
    else (rows[index - 1] ?? input).focus()
  }

  const changePage = (id: SearchPage) => {
    if (id === 'tasks') setIncludeTasks(true)
    setPage(id)
    inputRef.current?.focus()
  }
  const emptySessions = !!query && !pending && !results?.error && !hits.length && !handlinger.length
  // The sidebar is pinned first. Sort a copy by activity within the current session scope.
  const recent = !query && page === 'sessions' && config && indexes
    ? (indexes.recent ?? []).flatMap(s => {
        const group = grupperAf(s)
        if (!indexes.sessionIds.has(s.id) || (group !== 'chat' && group !== 'kode')) return []
        const hit: SessionHit = { session_id: s.id, title: s.title, snippet: '', kind: group === 'kode' ? 'code' : 'chat' }
        return [{ hit, time: Date.parse(s.updated_at) || 0 }]
      }).sort((a, b) => b.time - a.time).slice(0, 6)
    : []
  const sessionRows = <>
    {recent.length > 0 && <div className="search-gruppe">Seneste samtaler</div>}
    {recent.map(({ hit }) => (
      <button key={hit.session_id} type="button" className="search-hit" onClick={() => pick(hit)}>
        <span className="search-task-heading">
          <MessageSquare size={14} />
          <span className="search-hit-title">{hit.title || '(uden titel)'}</span>
          <span className="search-task-status">{hit.kind === 'code' ? 'Code' : 'Chat'}</span>
        </span>
      </button>
    ))}
    {handlinger.length > 0 && <>
      <div className="search-gruppe">Gå til</div>
      {handlinger.map(h => <button key={h.id} type="button" className="search-hit" onClick={() => gaaTil(h.id)}>
        <span className="search-hit-title">{h.navn}</span>
        {h.hvad && <span className="search-hit-snippet">{h.hvad}</span>}
      </button>)}
    </>}
    {pending ? <div role="status" className="search-empty">Søger…</div>
      : query && results?.error ? <div role="alert" className="search-empty">Søgningen mislykkedes.</div>
        : null}
    {hits.length > 0 && <div className="search-gruppe">Samtaler</div>}
    {hits.map(h => (
      <button key={h.session_id} type="button" className="search-hit" onClick={() => pick(h)}>
        <span className="search-hit-title">{h.title || '(uden titel)'}</span>
        {h.snippet && <span className="search-hit-snippet">{h.snippet}</span>}
      </button>
    ))}
  </>
  const pages = { sessions: combined ? 'Alle' : 'Samtaler', tasks: 'Opgaver', library: 'Bibliotek' } as const
  return (
    <dialog ref={dialog} className="search-overlay" aria-label="Søg i Desk"
      onKeyDown={navigateHits}
      onCancel={e => { if (e.target === e.currentTarget) { e.preventDefault(); onClose() } }}
      onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className="search-box">
        {indexes && <div className="search-pages">
          {(Object.keys(pages) as SearchPage[]).map(id => (
            <button type="button" key={id} aria-pressed={page === id}
              onClick={() => changePage(id)}>{pages[id]}</button>
          ))}
          <button type="button" aria-label="Luk søgning" onClick={onClose}><X size={15}/></button>
        </div>}
        <input ref={inputRef} className="search-input" type="text" aria-label={pages[page]}
          placeholder={page === 'tasks' ? 'Søg i sideopgaver…' : page === 'library' ? 'Søg i kilder, journaler, rapporter og filer…'
            : combined ? 'Søg efter samtale eller opgave…' : onNavigate ? 'Søg i samtaler, eller gå til…' : 'Søg i samtaler…'}
          value={q} onChange={e => setQ(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Escape') { e.preventDefault(); onClose() }
            if (e.key !== 'Enter' || e.nativeEvent.isComposing) return
            if (page !== 'sessions' || emptySessions) {
              dialog.current?.querySelector<HTMLButtonElement>('.search-results:not([hidden]) .search-hit')?.click()
            } else if (hits[0]) pick(hits[0])
            else if (recent[0]) pick(recent[0].hit)
            else if (!pending && handlinger[0]) gaaTil(handlinger[0].id)
          }}
        />
        {config && indexes
          ? <SearchIndexes key={page === 'library' ? 'files' : 'tasks'} page={page} config={config}
              query={query} actions={{ ...indexes, close: onClose }} includeTasks={includeTasks}
              onShowTasks={() => changePage('tasks')} emptySessions={emptySessions}>
              {page === 'sessions' && sessionRows}
            </SearchIndexes>
          : <div className="search-results">{sessionRows}
              {emptySessions && <div className="search-empty">Ingen match.</div>}
            </div>}
      </div>
    </dialog>
  )
}
