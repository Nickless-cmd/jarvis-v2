import { useEffect, useRef, useState } from 'react'
import { Terminal, Plus, MoreHorizontal, Maximize2, Minimize2, X, RotateCcw } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import { TerminalPane } from './TerminalPane'

interface TermTab {
  id: string
  label: string
  cwd: string
  resetKey: number
}

let tabSeq = 1

function shortRepoLabel(root: string, kind: 'container' | 'workstation'): string {
  if (!root || root === 'repo') return 'jarvis-v2'
  if (kind === 'workstation') {
    const clean = root.replace(/\/+$/, '')
    return clean.split('/').pop() || clean
  }
  return root
}

/**
 * Selvstændigt Terminal-panel (1:1 efter referencebillede 05 og 09).
 *
 * Bevarer terminalfunktionalitet, sessionstilknytning og livscyklus gennem
 * TerminalPane (xterm.js). Flere terminal-faner holdes monterede med CSS, så
 * layoutændringer, resizing eller maksimering af søskendepaneler aldrig
 * nulstiller sessionen.
 */
export function TerminalPanel({
  config,
  kind,
  root,
  fuld = false,
  onFuld,
  onClose,
}: {
  config: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  onClose: () => void
}) {
  const baseCwd = kind === 'workstation' ? root : ''
  const repoLabel = shortRepoLabel(root, kind)
  const [tabs, setTabs] = useState<TermTab[]>(() => [
    { id: `t-${tabSeq++}`, label: repoLabel, cwd: baseCwd, resetKey: 0 },
  ])
  const [activeId, setActiveId] = useState<string>(() => tabs[0]!.id)
  const [menuOpen, setMenuOpen] = useState(false)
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

  const addTab = () => {
    const next: TermTab = {
      id: `t-${tabSeq++}`,
      label: repoLabel,
      cwd: baseCwd,
      resetKey: 0,
    }
    setTabs((prev) => [...prev, next])
    setActiveId(next.id)
  }

  const closeTab = (id: string) => {
    setTabs((prev) => {
      if (prev.length <= 1) {
        onClose()
        return prev
      }
      const next = prev.filter((t) => t.id !== id)
      if (activeId === id) setActiveId(next[next.length - 1]!.id)
      return next
    })
  }

  const resetActive = () => {
    setTabs((prev) => prev.map((t) => (t.id === activeId ? { ...t, resetKey: t.resetKey + 1 } : t)))
    setMenuOpen(false)
  }

  return (
    <aside className="terminal-panel" aria-label="Terminal">
      <div className="desk-panel-head terminal-panel-head">
        <div className="terminal-head-tabs">
          {tabs.length === 1 ? (
            <div className="terminal-head-title">
              <Terminal size={14} className="terminal-head-icon" aria-hidden="true" />
              <span className="terminal-head-name">Terminal</span>
              <span className="terminal-head-repo">{repoLabel}</span>
            </div>
          ) : (
            tabs.map((tab, idx) => (
              <div
                key={tab.id}
                className={`terminal-tab${tab.id === activeId ? ' active' : ''}`}
              >
                <button
                  type="button"
                  className="terminal-tab-btn"
                  onClick={() => setActiveId(tab.id)}
                >
                  <Terminal size={13} aria-hidden="true" />
                  <span>Terminal {idx + 1}</span>
                </button>
                <button
                  type="button"
                  className="terminal-tab-close"
                  aria-label={`Luk terminal ${idx + 1}`}
                  onClick={() => closeTab(tab.id)}
                >
                  <X size={11} />
                </button>
              </div>
            ))
          )}
          <button
            type="button"
            className="desk-head-btn"
            aria-label="Ny terminal"
            title="Ny terminal"
            onClick={addTab}
          >
            <Plus size={15} />
          </button>
        </div>

        <div className="desk-panel-actions">
          <div className="desk-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className="desk-head-btn"
              aria-label="Terminal-handlinger"
              title="Flere handlinger"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((o) => !o)}
            >
              <MoreHorizontal size={15} />
            </button>
            {menuOpen && (
              <div className="desk-panel-menu" role="menu">
                <button type="button" role="menuitem" className="desk-panel-menu-item" onClick={resetActive}>
                  <RotateCcw size={13} />
                  <span>Genstart session</span>
                </button>
              </div>
            )}
          </div>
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

      <div className="terminal-panel-body">
        {tabs.map((tab) => (
          <div
            key={`${tab.id}:${tab.resetKey}`}
            className="terminal-tab-host"
            style={{ display: tab.id === activeId ? 'flex' : 'none' }}
          >
            <TerminalPane cwd={tab.cwd} kind={kind} config={config} />
          </div>
        ))}
      </div>
    </aside>
  )
}
