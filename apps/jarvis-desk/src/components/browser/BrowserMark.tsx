import { createPortal } from 'react-dom'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Scan, X } from 'lucide-react'
import { pickArea, type Area } from '../../../electron/areaPicker'
import './browserMark.css'

export interface BrowserMark extends Area {
  tab: number
  source: 'Desk' | 'PWA'
}

export function asBrowserMark(area: Area, tab: number, source: BrowserMark['source']): BrowserMark | null {
  const { x, y, w, h, width, height } = area
  if (![tab, x, y, w, h, width, height].every(Number.isSafeInteger) ||
      Math.min(tab, x, y) < 0 || Math.min(w, h) < 1 || x + w > width || y + h > height ||
      width > 32768 || height > 32768) return null
  return { tab, source, x, y, w, h, width, height }
}

export function browserMarkText(m: BrowserMark) {
  const pct = (n: number, d: number) => String(Math.round(n * 1000 / d) / 10).replace('.', ',')
  return `Jeg har markeret et område i ${m.source}-browseren, fane-id ${m.tab}. ` +
    `Ved markering var det synlige udsnit ${m.width} × ${m.height} px. ` +
    `Område fra øverste venstre hjørne (x=${m.x}, y=${m.y}), ${m.w} × ${m.h} px. ` +
    `Midtpunkt ${pct(m.x + m.w / 2, m.width)} % fra venstre og ${pct(m.y + m.h / 2, m.height)} % fra toppen.`
}

// Same scope as file references. Never put a browser mark in persisted drafts,
// history suggestions, a different conversation or another workspace.
export function useBrowserDraft(key: string) {
  const focusEditor = useRef<(() => void) | null>(null)
  const [stored, set] = useState<{ key: string; mark: BrowserMark } | null>(null)
  useEffect(() => { set(prev => prev?.key === key ? prev : null) }, [key])
  return useMemo(() => key ? ({
    key, focusEditor,
    mark: stored?.key === key ? stored.mark : null,
    add: (mark: BrowserMark) => set({ key, mark }),
    clear: () => set(prev => prev?.key === key ? null : prev),
  }) : undefined, [key, stored])
}

export type BrowserDraft = NonNullable<ReturnType<typeof useBrowserDraft>>
export type AreaBridge = {
  pickArea?: (id: number) => Promise<Area | null>
  cancelArea?: () => Promise<void>
}

function Rectangle({ mark: m, outline = false }: { mark: BrowserMark; outline?: boolean }) {
  return <span aria-hidden className={outline ? 'browser-mark-outline' : undefined}
    style={{ left: 100*m.x/m.width+'%', top: 100*m.y/m.height+'%',
      width: 100*m.w/m.width+'%', height: 100*m.h/m.height+'%' }} />
}

function Map({ mark: m }: { mark: BrowserMark }) {
  return <span className="browser-mark-map" aria-hidden style={{ aspectRatio: m.width / m.height }}>
    <Rectangle mark={m} />
  </span>
}

function PageOutline({ mark, host }: { mark: BrowserMark; host: HTMLElement }) {
  // A reflow can move the selected element. Keep the original geometry in
  // the message but never stretch an old outline onto a different viewport.
  const [moved, setMoved] = useState(false)
  useEffect(() => {
    const observe = new ResizeObserver(() => {
      if (host.clientWidth !== mark.width || host.clientHeight !== mark.height) setMoved(true)
    })
    observe.observe(host)
    return () => observe.disconnect()
  }, [host, mark])
  return createPortal(<div className="browser-mark-guard" aria-hidden
    onContextMenu={e => e.preventDefault()}>
    {!moved && <Rectangle mark={mark} outline />}
  </div>, host)
}

function Preview({ mark, draft, dismiss, retry }: {
  mark: BrowserMark; draft: BrowserDraft; dismiss: () => void; retry: () => void
}) {
  const [detail, setDetail] = useState(false)
  const region = useRef<HTMLElement>(null)
  useEffect(() => { region.current?.focus({ preventScroll: true }) }, [])
  return <section ref={region} tabIndex={-1} className="browser-mark-preview"
    aria-label="Forhåndsvisning af browserområde"
    onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); dismiss() } }}>
    <div className="browser-mark-info">
      {detail ? <div className="browser-mark-text" tabIndex={0}>{browserMarkText(mark)}</div> : <>
        <Map mark={mark} />
        <div>
          <strong>Område · {mark.w} × {mark.h} px</strong>
          <span>Kun placering deles</span>
        </div>
      </>}
      <button type="button" aria-expanded={detail} onClick={() => setDetail(!detail)}>
        {detail ? 'Skjul besked' : 'Vis besked'}
      </button>
    </div>
    <div className="browser-mark-actions">
      <button type="button" onClick={retry}>Markér igen</button>
      <button type="button" onClick={dismiss}>Annullér</button>
      <button type="button" onClick={() => { draft.add(mark); dismiss() }}>
        {draft.mark ? 'Erstat i kladde' : 'Føj til kladde'}
      </button>
    </div>
  </section>
}

export function DraftMark({ draft, editor }: {
  draft: BrowserDraft
  editor: React.RefObject<HTMLTextAreaElement | null>
}) {
  const { focusEditor, mark: m } = draft
  // The composer may be covered by the dock until it closes. Never focus
  // a replacement composer if the owner switches sessions in that frame.
  useLayoutEffect(() => {
    let frame: number | undefined
    focusEditor.current = () => {
      if (frame !== undefined) cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => editor.current?.focus({ preventScroll: true }))
    }
    return () => {
      focusEditor.current = null
      if (frame !== undefined) cancelAnimationFrame(frame)
    }
  }, [editor, focusEditor, m])
  if (!m) return null
  return <button type="button" className="browser-mark-chip" onClick={draft.clear}
    title={browserMarkText(m)} aria-label="Fjern browserområde">
    <Map mark={m} /> Browserområde · {m.w} × {m.h} <X size={13} />
  </button>
}

export function MarkButton({ draft, tab, native, holder, page, onReview }: {
  onReview: (active: boolean) => void
  draft: BrowserDraft
  page: string
  tab: number
  native?: AreaBridge
  holder: React.RefObject<HTMLDivElement | null>
}) {
  const active = useRef<AbortController | null>(null)
  const held = useRef<AbortController | null>(null)
  const button = useRef<HTMLButtonElement>(null)
  const [picking, setPicking] = useState(false)
  const [preview, setPreview] = useState<BrowserMark | null>(null)
  const [failed, setFailed] = useState(false)
  useLayoutEffect(() => {
    setPreview(null)
    setFailed(false)
    return () => {
      active.current?.abort()
      held.current?.abort()
      held.current = null
    }
  }, [page])
  useLayoutEffect(() => {
    if (!preview) return
    onReview(true)
    return () => onReview(false)
  }, [preview, onReview])

  function releasePreview() {
    held.current?.abort()
    held.current = null
    setPreview(null)
  }

  async function begin() {
    if (active.current || !holder.current) return
    const request = new AbortController()
    active.current = request
    setFailed(false)
    setPicking(true)
    request.signal.addEventListener('abort', () => {
      if (native) void native.cancelArea?.().catch(() => undefined)
    }, { once: true })
    try {
      const area = native
        ? await native.pickArea?.(tab)
        : await pickArea(holder.current, request.signal)
      if (!area || request.signal.aborted) return
      const mark = asBrowserMark(area, tab, native ? 'Desk' : 'PWA')
      if (!mark) { request.abort(); setFailed(true); return }
      if (native) held.current = request
      setPreview(mark)
    } catch {
      if (!request.signal.aborted) { request.abort(); setFailed(true) }
    } finally {
      if (active.current === request) {
        active.current = null
        setPicking(false)
      }
    }
  }

  function dismiss() {
    releasePreview()
    requestAnimationFrame(() => button.current?.focus({ preventScroll: true }))
  }

  if (native && !native.pickArea) return null
  return <>
    <button ref={button} type="button" className="browser-mark-pick" aria-pressed={picking}
      onClick={picking ? () => active.current?.abort() : () => { releasePreview(); void begin() }}>
      <Scan size={14} />{picking ? 'Annullér' : 'Vis Jarvis'}
    </button>
    {failed && <span role="alert">Markér området igen.</span>}
    {preview && <Preview mark={preview} draft={draft} dismiss={dismiss}
      retry={() => { releasePreview(); void begin() }} />}
    {preview && !native && holder.current && <PageOutline mark={preview} host={holder.current} />}
  </>
}
