import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronRight, ChevronDown, File, FileText, Code2, Database } from 'lucide-react'
import type { TreeEntry, ApiConfig } from '../../lib/api'
import { getTreeCached, peekTree } from '../../lib/treeCache'

const MUTED_DIRS = new Set([
  '__pycache__', 'node_modules', '.pytest_cache', '.ruff_cache', '.mypy_cache',
  'dist', 'build', '.venv', 'venv', '.next', '.cache', 'coverage',
])

const CODE_EXTS = new Set([
  'ts', 'tsx', 'js', 'jsx', 'mjs', 'cjs', 'py', 'yaml', 'yml', 'json',
  'css', 'scss', 'html', 'htm', 'sh', 'bash', 'toml', 'rs', 'go', 'c', 'cpp', 'h', 'xml',
])

const DOC_EXTS = new Set(['md', 'mdx', 'rst', 'txt'])
const DB_EXTS = new Set(['db', 'sqlite', 'sqlite3', 'sql'])

function FileIcon({ name }: { name: string }) {
  const lower = name.toLowerCase()
  const ext = lower.includes('.') ? lower.split('.').pop() ?? '' : ''
  if (DB_EXTS.has(ext)) return <Database size={14} className="filetree-icon" aria-hidden="true" />
  if (CODE_EXTS.has(ext)) return <Code2 size={14} className="filetree-icon" aria-hidden="true" />
  if (DOC_EXTS.has(ext)) return <FileText size={14} className="filetree-icon" aria-hidden="true" />
  return <File size={14} className="filetree-icon" aria-hidden="true" />
}

/** Rekursivt fil-træ for Desk. Loader børn lazily ved ekspander; mapper
 *  caches (treeCache) så panel/tab-skift ikke re-henter samme mappe (tungt lokalt).
 *  highlightPath (Jarvis-eksplicit) auto-ekspanderer + scroller-til + åbner filen;
 *  activePath (live: filer Jarvis læser/skriver netop nu) markeres diskret uden at
 *  åbne preview. onContext åbner højreklik-menuen (editor/terminal). */
export function FileTree({
  config, kind, root, path = '', onOpenFile, highlightPath, activePath, onContext,
  filter = '', showHidden = true, collapseSeq = 0, refreshSeq = 0,
}: {
  config: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  path?: string
  onOpenFile: (fullPath: string) => void
  highlightPath?: string
  activePath?: string
  onContext?: (fullPath: string, x: number, y: number) => void
  filter?: string
  showHidden?: boolean
  collapseSeq?: number
  refreshSeq?: number
}) {
  // Cache-first: instant render hvis mappen er kendt, ellers hent + gem.
  const [entries, setEntries] = useState<TreeEntry[] | null>(() => peekTree(kind, root, path) ?? null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let cancelled = false
    setError(null)
    const cached = peekTree(kind, root, path)
    if (cached) setEntries(cached)
    getTreeCached(config, kind, root, path)
      .then((e) => { if (!cancelled) setEntries(e) })
      .catch((err) => {
        if (!cancelled) { setEntries([]); setError(err instanceof Error ? err.message : 'ukendt fejl') }
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, root, path, refreshSeq])

  const visibleEntries = useMemo(() => {
    if (!entries) return null
    const q = filter.trim().replace(/^\?+/, '').trim().toLowerCase()
    const filtered = entries.filter((e) => {
      if (!showHidden && e.name.startsWith('.')) return false
      if (!q) return true
      return e.name.toLowerCase().includes(q)
    })
    // Mapper før filer, alfabetisk (1:1 med referencebillede 08)
    return [...filtered].sort((a, b) => {
      if (a.kind !== b.kind) return a.kind === 'dir' ? -1 : 1
      return a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })
    })
  }, [entries, filter, showHidden])

  if (visibleEntries === null) return <div className="filetree-loading">…</div>
  if (error) return <div className="filetree-error">Kunne ikke hente filer: {error}</div>
  if (visibleEntries.length === 0 && !path) {
    return <div className="filetree-empty">{filter.trim() ? 'Ingen matchende filer.' : 'Tom mappe.'}</div>
  }
  return (
    <ul className={`filetree${path ? ' filetree-nested' : ' filetree-root'}`}>
      {visibleEntries.map((e) => (
        <TreeNode key={e.name} config={config} kind={kind} root={root}
          path={path ? `${path}/${e.name}` : e.name} entry={e}
          onOpenFile={onOpenFile} highlightPath={highlightPath} activePath={activePath} onContext={onContext}
          showHidden={showHidden} collapseSeq={collapseSeq} refreshSeq={refreshSeq} />
      ))}
    </ul>
  )
}

function TreeNode({
  config, kind, root, path, entry, onOpenFile, highlightPath, activePath, onContext,
  showHidden, collapseSeq, refreshSeq,
}: {
  config: ApiConfig; kind: 'container' | 'workstation'; root: string
  path: string; entry: TreeEntry; onOpenFile: (p: string) => void
  highlightPath?: string; activePath?: string
  onContext?: (p: string, x: number, y: number) => void
  showHidden?: boolean; collapseSeq?: number; refreshSeq?: number
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLLIElement>(null)
  const isFile = entry.kind === 'file'
  const isMuted = entry.kind === 'dir' && MUTED_DIRS.has(entry.name)
  // Eksplicit highlight (Jarvis pegede) vs. live aktiv-fil (læser/skriver nu).
  const isTarget = !!highlightPath && isFile && highlightPath === path
  const isActive = !!activePath && isFile && activePath === path
  const onPath = (p?: string) => !!p && entry.kind === 'dir' && (p === path || p.startsWith(path + '/'))
  const onTargetPath = onPath(highlightPath) || onPath(activePath)

  // Fold alle mapper sammen når collapseSeq stiger.
  useEffect(() => {
    if (collapseSeq && collapseSeq > 0) setOpen(false)
  }, [collapseSeq])

  // Forfader-mapper på en highlight/aktiv-sti auto-ekspanderes (kaskaderer ned).
  useEffect(() => { if (onTargetPath) setOpen(true) }, [onTargetPath])

  // Mål-/aktiv-filen scrolles ind i view. scrollIntoView mangler i jsdom → guard.
  useEffect(() => {
    if ((isTarget || isActive) && ref.current?.scrollIntoView) {
      ref.current.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
  }, [isTarget, isActive])

  if (isFile) {
    return (
      <li
        ref={ref}
        className={`filetree-file ${isTarget ? 'highlight' : ''} ${isActive ? 'active-file' : ''}`}
        onClick={() => onOpenFile(path)}
        onContextMenu={onContext ? (e) => { e.preventDefault(); onContext(path, e.clientX, e.clientY) } : undefined}
        title={path}
      >
        <FileIcon name={entry.name} />
        <span className="filetree-name">{entry.name}</span>
      </li>
    )
  }
  return (
    <li className="filetree-dir">
      <div
        className={`filetree-dir-row${isMuted ? ' is-muted' : ''}`}
        onClick={() => setOpen((o) => !o)}
        title={path}
      >
        {open
          ? <ChevronDown size={13} className="filetree-chev" aria-hidden="true" />
          : <ChevronRight size={13} className="filetree-chev" aria-hidden="true" />}
        <span className="filetree-name">{entry.name}</span>
      </div>
      {open && (
        <FileTree config={config} kind={kind} root={root} path={path}
          onOpenFile={onOpenFile} highlightPath={highlightPath} activePath={activePath} onContext={onContext}
          filter="" showHidden={showHidden} collapseSeq={collapseSeq} refreshSeq={refreshSeq} />
      )}
    </li>
  )
}
