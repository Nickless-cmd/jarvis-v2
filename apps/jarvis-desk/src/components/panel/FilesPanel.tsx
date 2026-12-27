import { useEffect, useRef, useState } from 'react'
import {
  ChevronsDownUp, List, MoreHorizontal, Maximize2, Minimize2, X, Search,
  RotateCw, Eye, EyeOff, ArrowLeft,
} from 'lucide-react'
import { FileTree } from './FileTree'
import type { CodeFile } from '../../contexts/ArtifactNavigation'
import { FileContextMenu } from './FileContextMenu'
import { CodeBlock } from '../rich/CodeBlock'
import { invalidateTree } from '../../lib/treeCache'
import { getActiveFile, getFile, openExternal, type ApiConfig } from '../../lib/api'

const PLAIN_LANGS = new Set(['', 'text', 'plaintext', 'txt', 'log'])

/**
 * Selvstændigt Fil-panel (1:1 efter referencebillede 08 og 12).
 *
 * Struktur:
 *  - Header (44px): titel «Files» + maksimér (⤢) + luk (×)
 *  - Værktøjslinje (44px): fold-alle, træ-visning, «⋯»-menu (opdatér / skjulte filer)
 *  - Søge-/filterfelt med forstørrelsesglas
 *  - Scrollbart filtræ (eller inline filforhåndsvisning med tilbage-knap)
 *
 * Bruger Jarvis' eksisterende `/chat/tree` og `/chat/file` med uændrede
 * adgangs- og sikkerhedsgrænser.
 */
export function FilesPanel({
  config,
  kind,
  root,
  highlightPath,
  fileRequest,
  fuld = false,
  onFuld,
  onClose,
  onOpenFileExternal,
  onOpenTerminal,
}: {
  config: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  highlightPath?: string
  fileRequest?: CodeFile
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  onClose: () => void
  onOpenFileExternal?: (path: string) => void
  onOpenTerminal?: () => void
}) {
  const [filter, setFilter] = useState('')
  const [showHidden, setShowHidden] = useState(true)
  const [collapseSeq, setCollapseSeq] = useState(0)
  const [refreshSeq, setRefreshSeq] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)
  const [activePath, setActivePath] = useState('')
  const [menu, setMenu] = useState<{ path: string; x: number; y: number } | null>(null)
  const [previewPath, setPreviewPath] = useState<string | null>(null)
  const [previewContent, setPreviewContent] = useState('')
  const [previewLang, setPreviewLang] = useState('')
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewFailed, setPreviewFailed] = useState(false)
  const request = useRef(0)
  const previewRef = useRef<HTMLDivElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!menuOpen) return
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false)
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [menuOpen])

  useEffect(() => {
    let cancelled = false
    const tick = () => {
      if (document.hidden) return
      getActiveFile(config)
        .then((r) => { if (!cancelled) setActivePath(r.path || '') })
        .catch(() => { /* best effort */ })
    }
    tick()
    const id = window.setInterval(tick, 3000)
    return () => { cancelled = true; window.clearInterval(id) }
  }, [config])

  const openFile = (relPath: string) => {
    const ticket = ++request.current
    if (onOpenFileExternal) {
      onOpenFileExternal(relPath)
      return
    }
    setPreviewPath(relPath)
    setPreviewContent('')
    setPreviewLang('')
    setPreviewLoading(true)
    setPreviewFailed(false)
    getFile(config, root, relPath, kind)
      .then((f) => {
        if (ticket !== request.current) return
        setPreviewContent(f.content)
        setPreviewLang(f.language || '')
      })
      .catch(() => {
        if (ticket === request.current) setPreviewFailed(true)
      })
      .finally(() => { if (ticket === request.current) setPreviewLoading(false) })
  }

  useEffect(() => {
    if (highlightPath && highlightPath.trim()) openFile(highlightPath.trim())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlightPath])

  useEffect(() => {
    if (fileRequest && fileRequest.root === root && fileRequest.kind === kind) {
      openFile(fileRequest.rel)
    }
    // Each navigation (including a repeated click) has its own request object.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileRequest, root, kind])

  useEffect(() => {
    if (fileRequest && previewPath === fileRequest.rel) {
      previewRef.current?.focus({ preventScroll: true })
      previewRef.current?.scrollIntoView?.({ block: 'nearest' })
    }
  }, [fileRequest, previewPath])

  const refreshTree = () => {
    invalidateTree(kind, root, '')
    setRefreshSeq((n) => n + 1)
    setMenuOpen(false)
  }

  return (
    <aside className="files-panel" aria-label="Filer">
      <div className="desk-panel-head">
        <span className="desk-panel-title">Files</span>
        <div className="desk-panel-actions">
          {onFuld && (
            <button
              type="button"
              className="desk-head-btn"
              onClick={() => onFuld(!fuld)}
              aria-label={fuld ? 'Formindsk' : 'Fuld visning'}
              title={fuld ? 'Formindsk' : 'Fuld visning'}
            >
              {fuld ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
          )}
          <button type="button" className="desk-head-btn" onClick={onClose} aria-label="Luk" title="Luk">
            <X size={15} />
          </button>
        </div>
      </div>

      {previewPath ? (
        <div className="files-preview" tabIndex={-1} ref={previewRef} aria-label={previewPath}>
          <div className="files-preview-bar">
            <button
              type="button"
              className="desk-head-btn"
              aria-label="Tilbage til filtræ"
              onClick={() => setPreviewPath(null)}
            >
              <ArrowLeft size={14} />
            </button>
            <span className="files-preview-path" title={previewPath}>{previewPath}</span>
          </div>
          <div className="files-preview-body">
            {previewLoading ? (
              <div className="filetree-loading">Henter…</div>
            ) : previewFailed ? (
              <div role="alert">Filen kan være flyttet, slettet eller utilgængelig.
                <button type="button" onClick={() => openFile(previewPath)}>Prøv igen</button>
              </div>
            ) : PLAIN_LANGS.has(previewLang.toLowerCase()) ? (
              <pre className="codepanel-content">{previewContent}</pre>
            ) : (
              <CodeBlock code={previewContent} lang={previewLang} />
            )}
          </div>
        </div>
      ) : (
        <>
          <div className="files-toolbar">
            <div className="files-toolbar-right">
              <button
                type="button"
                className="desk-head-btn"
                aria-label="Fold alle mapper sammen"
                title="Fold alle mapper sammen"
                onClick={() => setCollapseSeq((n) => n + 1)}
              >
                <ChevronsDownUp size={15} />
              </button>
              <button
                type="button"
                className="desk-head-btn is-active"
                aria-label="Trævisning"
                title="Trævisning"
              >
                <List size={15} />
              </button>
              <div className="desk-menu-wrap" ref={menuRef}>
                <button
                  type="button"
                  className="desk-head-btn"
                  aria-label="Flere filhandlinger"
                  title="Flere handlinger"
                  aria-haspopup="menu"
                  aria-expanded={menuOpen}
                  onClick={() => setMenuOpen((o) => !o)}
                >
                  <MoreHorizontal size={15} />
                </button>
                {menuOpen && (
                  <div className="desk-panel-menu" role="menu">
                    <button type="button" role="menuitem" className="desk-panel-menu-item" onClick={refreshTree}>
                      <RotateCw size={13} />
                      <span>Opdatér træ</span>
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      className="desk-panel-menu-item"
                      onClick={() => { setShowHidden((s) => !s); setMenuOpen(false) }}
                    >
                      {showHidden ? <EyeOff size={13} /> : <Eye size={13} />}
                      <span>{showHidden ? 'Skjul skjulte filer' : 'Vis skjulte filer'}</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="files-search-wrap">
            <div className="files-search-box">
              <Search size={14} className="files-search-icon" aria-hidden="true" />
              <input
                type="text"
                className="files-search-input"
                value={filter}
                placeholder="Filter, or ? to search in files"
                aria-label="Filtrér filer"
                spellCheck={false}
                onChange={(e) => setFilter(e.target.value)}
              />
              {filter && (
                <button
                  type="button"
                  className="files-search-clear"
                  aria-label="Ryd filter"
                  onClick={() => setFilter('')}
                >
                  <X size={12} />
                </button>
              )}
            </div>
          </div>

          <div className="files-tree-scroll">
            <FileTree
              config={config}
              kind={kind}
              root={root}
              onOpenFile={openFile}
              highlightPath={highlightPath}
              activePath={activePath}
              onContext={(p, x, y) => setMenu({ path: p, x, y })}
              filter={filter}
              showHidden={showHidden}
              collapseSeq={collapseSeq}
              refreshSeq={refreshSeq}
            />
          </div>
        </>
      )}

      {menu && (
        <FileContextMenu
          x={menu.x}
          y={menu.y}
          onEditor={() => {
            if (kind === 'workstation') {
              void openExternal(config, root, menu.path, kind).catch(() => {})
            } else {
              openFile(menu.path)
            }
          }}
          onTerminal={() => onOpenTerminal?.()}
          onClose={() => setMenu(null)}
        />
      )}
    </aside>
  )
}
