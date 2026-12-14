import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  X, ChevronRight, ChevronDown, FileText, Maximize2, Minimize2,
  Search, List, MoreHorizontal, Circle, CheckCircle2, ArrowUpRight, RotateCw,
} from 'lucide-react'
import { getReviewAendringer, type ReviewAendringer, type ReviewFil } from '../../lib/coworkApi'
import type { ApiConfig } from '../../lib/api'

/** Kun filnavnet — panelet viser basename som i referencen (billede-06); fuld sti ligger i title. */
function basename(sti: string): string {
  const i = sti.lastIndexOf('/')
  return i === -1 ? sti : sti.slice(i + 1)
}

interface DiffRow {
  kind: 'add' | 'del' | 'ctx' | 'hunk'
  oldNum: number | null
  newNum: number | null
  text: string
}

/** Parser unified diff for én fil til nummererede rækker (1:1 med referencebillede 06). */
function parseFileDiff(raw: string): DiffRow[] {
  if (!raw) return []
  const lines = raw.split('\n')
  const rows: DiffRow[] = []
  let oldLine = 0
  let newLine = 0
  let inHunk = false

  for (const line of lines) {
    if (
      line.startsWith('diff --git ') ||
      line.startsWith('index ') ||
      line.startsWith('--- ') ||
      line.startsWith('+++ ') ||
      line.startsWith('new file mode') ||
      line.startsWith('deleted file mode') ||
      line.startsWith('\\ No newline')
    ) {
      continue
    }
    if (line.startsWith('@@')) {
      const m = line.match(/@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/)
      if (m) {
        oldLine = Number(m[1])
        newLine = Number(m[2])
      }
      if (inHunk) {
        rows.push({ kind: 'hunk', oldNum: null, newNum: null, text: line })
      }
      inHunk = true
      continue
    }
    if (!inHunk) continue
    if (line.startsWith('+')) {
      rows.push({ kind: 'add', oldNum: null, newNum: newLine++, text: line.slice(1) })
    } else if (line.startsWith('-')) {
      rows.push({ kind: 'del', oldNum: oldLine++, newNum: null, text: line.slice(1) })
    } else if (line.startsWith(' ') || line === '') {
      rows.push({ kind: 'ctx', oldNum: oldLine++, newNum: newLine++, text: line.startsWith(' ') ? line.slice(1) : '' })
    }
  }
  return rows
}

/**
 * Selvstændigt Ændringer-panel (1:1 efter referencebillede 06, 09, 10 og 11).
 *
 * Struktur:
 *  - Header (44px): `main → <branch> ▾` til venstre; `🔍`, `≡`, `⋯`, `⤢`, `×` til højre
 *  - Scrollbar fil- og diff-visning med sticky filoverskrifter (`∨ [ikon] fil +N ○ ↗ ⋯`),
 *    to linjenummer-kolonner, 3px venstre ændringsmarkering og dæmpede grøn/rød diff-farver.
 */
export function ChangesPanel({
  config,
  onClose,
  testKoert = false,
  refreshKey = 0,
  onCount,
  kilde = 'server',
  rod = '',
  fokusFil = '',
  fuld = false,
  onFuld,
  onOpenFile,
}: {
  config?: ApiConfig
  onClose: () => void
  testKoert?: boolean
  refreshKey?: number
  onCount?: (antal: number) => void
  kilde?: 'server' | 'maskine'
  rod?: string
  fokusFil?: string
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  onOpenFile?: (path: string) => void
}) {
  const [data, setData] = useState<ReviewAendringer | null>(null)
  const [fejl, setFejl] = useState('')
  const [aabne, setAabne] = useState<Set<string>>(new Set())
  const [viewed, setViewed] = useState<Set<string>>(new Set())
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)
  const undervejs = useRef(false)
  const initExpanded = useRef(false)
  const menuRef = useRef<HTMLDivElement>(null)

  const hent = useCallback(() => {
    if (!config || undervejs.current) return
    undervejs.current = true
    getReviewAendringer(config, testKoert, kilde, rod)
      .then((d) => { setData(d); setFejl('') })
      .catch(() => setFejl('kunne ikke læse arbejdstræet'))
      .finally(() => { undervejs.current = false })
  }, [config, testKoert, kilde, rod])

  useEffect(() => {
    hent()
    const id = setInterval(() => { if (!document.hidden) hent() }, 4000)
    return () => clearInterval(id)
  }, [hent, refreshKey])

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

  const filer = useMemo(() => data?.files ?? [], [data?.files])
  const seneste = data?.seneste_commit

  // Åbn første filer automatisk når panelet åbnes med ændringer (som billede-06),
  // medmindre fokusFil allerede styrer valget.
  useEffect(() => {
    if (fokusFil) {
      setAabne((f) => new Set(f).add(fokusFil))
      initExpanded.current = true
    }
  }, [fokusFil])

  useEffect(() => {
    if (!initExpanded.current && filer.length === 1 && data?.diff) {
      initExpanded.current = true
      setAabne(new Set([filer[0]!.path]))
    }
  }, [filer, data?.diff])

  useEffect(() => { onCount?.(filer.length) }, [filer.length, onCount])

  const filtreredeFiler = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return filer
    return filer.filter((f) => f.path.toLowerCase().includes(q))
  }, [filer, searchQuery])

  const skift = (sti: string) => setAabne((f) => {
    const n = new Set(f)
    if (n.has(sti)) n.delete(sti); else n.add(sti)
    return n
  })

  const toggleAll = () => {
    if (aabne.size > 0) setAabne(new Set())
    else setAabne(new Set(filer.map((f) => f.path)))
  }

  const toggleViewed = (sti: string) => setViewed((v) => {
    const n = new Set(v)
    if (n.has(sti)) n.delete(sti); else n.add(sti)
    return n
  })

  /** Diff-hunks for ÉN fil ud af den samlede diff-tekst. */
  const hunksFor = (sti: string): string => {
    const tekst = data?.diff ?? ''
    if (!tekst) return ''
    const start = tekst.indexOf(`diff --git a/${sti}`)
    if (start < 0) return ''
    const naeste = tekst.indexOf('\ndiff --git ', start + 1)
    return tekst.slice(start, naeste < 0 ? undefined : naeste)
  }

  const branchName = data?.branch || '—'
  const baseRef = branchName && branchName !== 'main' && branchName !== '—' ? 'main' : branchName
  const targetRef = branchName && branchName !== 'main' && branchName !== '—'
    ? branchName
    : (kilde === 'maskine' ? 'din maskine' : 'arbejdstræ')

  return (
    <aside className="changes-panel" aria-label="Ændringer">
      <div className="desk-panel-head changes-head">
        <div className="changes-branch-ref" title={`${baseRef} → ${targetRef}`}>
          <span className="changes-gren">{baseRef}</span>
          <span className="changes-pil" aria-hidden="true">→</span>
          <span className="changes-maal">{targetRef}</span>
          <ChevronDown size={13} className="changes-caret" aria-hidden="true" />
        </div>

        <div className="desk-panel-actions">
          <button
            type="button"
            className={`desk-head-btn${searchOpen ? ' is-active' : ''}`}
            aria-label="Søg i ændringer"
            title="Søg i ændringer"
            onClick={() => setSearchOpen((o) => !o)}
          >
            <Search size={14} />
          </button>
          <button
            type="button"
            className="desk-head-btn"
            aria-label={aabne.size > 0 ? 'Fold alle filer sammen' : 'Fold alle filer ud'}
            title={aabne.size > 0 ? 'Fold alle sammen' : 'Fold alle ud'}
            onClick={toggleAll}
          >
            <List size={15} />
          </button>
          <div className="desk-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className="desk-head-btn"
              aria-label="Flere ændringshandlinger"
              title="Flere handlinger"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((o) => !o)}
            >
              <MoreHorizontal size={15} />
            </button>
            {menuOpen && (
              <div className="desk-panel-menu" role="menu">
                <button type="button" role="menuitem" className="desk-panel-menu-item" onClick={() => { hent(); setMenuOpen(false) }}>
                  <RotateCw size={13} />
                  <span>Opdatér diff</span>
                </button>
              </div>
            )}
          </div>
          {onFuld && (
            <button type="button" className="desk-head-btn jobs-close" onClick={() => onFuld(!fuld)}
                    aria-label={fuld ? 'Formindsk' : 'Fuld visning'}
                    title={fuld ? 'Formindsk' : 'Fuld visning'}>
              {fuld ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
          )}
          <button type="button" className="desk-head-btn jobs-close" onClick={onClose} aria-label="Luk">
            <X size={15} />
          </button>
        </div>
      </div>

      {searchOpen && (
        <div className="changes-search-bar">
          <Search size={13} className="files-search-icon" aria-hidden="true" />
          <input
            type="text"
            className="files-search-input"
            value={searchQuery}
            placeholder="Filtrér ændrede filer…"
            aria-label="Filtrér ændrede filer"
            autoFocus
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          {searchQuery && (
            <button type="button" className="files-search-clear" aria-label="Ryd filter" onClick={() => setSearchQuery('')}>
              <X size={12} />
            </button>
          )}
        </div>
      )}

      <div className="changes-scroll-body">
      {data?.fejl ? (
        <div className="changes-tom is-fejl">{data.fejl}</div>
      ) : fejl ? (
        <div className="changes-tom is-fejl">{fejl}</div>
      ) : !data ? (
        <div className="changes-tom">Henter…</div>
      ) : filer.length === 0 ? (
        seneste && (seneste.files?.length ?? 0) > 0 ? (
          <div className="changes-rent">
            <div className="changes-rent-linje">Ingen ændringer i arbejdstræet</div>
            <div className="changes-seneste-hoved">
              Sidste commit <code>{seneste.hash}</code>
            </div>
            <div className="changes-seneste-emne" title={seneste.subject}>{seneste.subject}</div>
            <div className="changes-opsummering">
              {seneste.files.length} {seneste.files.length === 1 ? 'fil' : 'filer'}
              <span className="git-add">+{seneste.added}</span>
              <span className="git-del">−{seneste.removed}</span>
            </div>
            <ul className="changes-liste">
              {seneste.files.map((f) => (
                <li key={f.path} className="changes-fil">
                  <div className="changes-fil-rk is-statisk">
                    <FileText size={13} className="changes-fil-ikon" />
                    <span className="changes-sti" title={f.path}>{basename(f.path)}</span>
                    {f.binary ? (
                      <span className="changes-binaer">binær</span>
                    ) : (
                      <>
                        <span className="git-add">+{f.added}</span>
                        <span className="git-del">−{f.removed}</span>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="changes-tom">Ingen ændringer</div>
        )
      ) : (
        <>
          <div className="changes-opsummering changes-opsummering-compact">
            <span>{filer.length} {filer.length === 1 ? 'fil' : 'filer'}</span>
            <span className="git-add">+{data.added}</span>
            <span className="git-del">−{data.removed}</span>
            {data.diff_truncated && (
              <span className="changes-klippet" title="Diff'en er for stor og er klippet">klippet</span>
            )}
          </div>
          <ul className="changes-liste">
            {filtreredeFiler.map((f: ReviewFil) => {
              const aaben = aabne.has(f.path)
              const isViewed = viewed.has(f.path)
              const hunks = aaben ? hunksFor(f.path) : ''
              const rows = aaben && hunks ? parseFileDiff(hunks) : []
              return (
                <li key={f.path} className={`changes-fil${isViewed ? ' is-viewed' : ''}`}>
                  <div className="changes-fil-hdr">
                    <button
                      type="button"
                      className="changes-fil-rk"
                      onClick={() => skift(f.path)}
                      aria-expanded={aaben}
                    >
                      {aaben ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                      <FileText size={13} className="changes-fil-ikon" />
                      <span className="changes-sti" title={f.path}>{basename(f.path)}</span>
                      {f.ny && <span className="changes-ny">ny</span>}
                      {f.binary ? (
                        <span className="changes-binaer">binær</span>
                      ) : f.ny && f.added === 0 ? (
                        <span className="changes-binaer">—</span>
                      ) : (
                        <span className="changes-stats">
                          {f.added > 0 && <span className="git-add">+{f.added}</span>}
                          {f.removed > 0 && <span className="git-del">−{f.removed}</span>}
                          {f.added === 0 && f.removed === 0 && <span className="git-add">+0</span>}
                        </span>
                      )}
                    </button>
                    <div className="changes-fil-tools">
                      <button
                        type="button"
                        className="changes-fil-toolbtn"
                        aria-label={isViewed ? `Markér ${f.path} som ikke gennemgået` : `Markér ${f.path} som gennemgået`}
                        title={isViewed ? 'Gennemgået' : 'Markér som gennemgået'}
                        onClick={() => toggleViewed(f.path)}
                      >
                        {isViewed ? <CheckCircle2 size={13} className="is-checked" /> : <Circle size={13} />}
                      </button>
                      {onOpenFile && (
                        <button
                          type="button"
                          className="changes-fil-toolbtn"
                          aria-label={`Åbn ${f.path}`}
                          title="Åbn fil"
                          onClick={() => onOpenFile(f.path)}
                        >
                          <ArrowUpRight size={13} />
                        </button>
                      )}
                    </div>
                  </div>
                  {aaben && (
                    rows.length > 0 ? (
                      <div className="changes-diff-table" role="region" aria-label={`Diff for ${f.path}`}>
                        {rows.map((row, idx) => (
                          <div key={idx} className={`diff-row diff-row-${row.kind}`}>
                            <span className="diff-ln diff-ln-old">{row.oldNum ?? ''}</span>
                            <span className="diff-ln diff-ln-new">{row.newNum ?? ''}</span>
                            <span className="diff-code">{row.text || ' '}</span>
                          </div>
                        ))}
                      </div>
                    ) : hunks ? (
                      <pre className="changes-diff">{hunks}</pre>
                    ) : (
                      <div className="changes-tom is-lille">
                        {data.diff_truncated ? 'Diff\'en er klippet — denne fil nåede ikke med.'
                          : 'Ingen tekst-diff for denne fil.'}
                      </div>
                    )
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
      </div>
    </aside>
  )
}
