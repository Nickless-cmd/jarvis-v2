import { useEffect, useMemo, useRef, useState } from 'react'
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
  const [stored, set] = useState<{ key: string; mark: BrowserMark } | null>(null)
  useEffect(() => { set(prev => prev?.key === key ? prev : null) }, [key])
  return useMemo(() => key ? ({
    key,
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

function Map({ mark: m }: { mark: BrowserMark }) {
  return <span className="browser-mark-map" aria-hidden style={{ aspectRatio: m.width / m.height }}>
    <span style={{ left: 100*m.x/m.width+'%', top: 100*m.y/m.height+'%',
      width: 100*m.w/m.width+'%', height: 100*m.h/m.height+'%' }} />
  </span>
}

export function DraftMark({ draft }: { draft: BrowserDraft }) {
  const m = draft.mark
  if (!m) return null
  return <button type="button" className="browser-mark-chip" onClick={draft.clear}
    title={browserMarkText(m)} aria-label="Fjern browserområde">
    <Map mark={m} /> Browserområde · {m.w} × {m.h} <X size={13} />
  </button>
}

export function MarkButton({ draft, tab, native, holder, page }: {
  draft: BrowserDraft
  page: string
  tab: number
  native?: AreaBridge
  holder: React.RefObject<HTMLDivElement | null>
}) {
  const active = useRef<AbortController | null>(null)
  const [picking, setPicking] = useState(false)
  const [preview, setPreview] = useState<BrowserMark | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    setPreview(null)
    setFailed(false)
    return () => { active.current?.abort() }
  }, [page])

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
      if (!mark) { setFailed(true); return }
      setPreview(mark)
    } catch {
      if (!request.signal.aborted) setFailed(true)
    } finally {
      if (active.current === request) {
        active.current = null
        setPicking(false)
      }
    }
  }

  if (native && !native.pickArea) return null
  return <>
    <button type="button" className="browser-mark-pick" aria-pressed={picking}
      onClick={picking ? () => active.current?.abort() : () => { setPreview(null); void begin() }}>
      <Scan size={14} />{picking ? 'Annullér' : preview ? 'Markér igen' : 'Vis Jarvis'}
    </button>
    {failed && <span role="alert">Markér området igen.</span>}
    {preview && <section className="browser-mark-preview" aria-label="Forhåndsvisning af browserområde">
      <Map mark={preview} />
      <span>{browserMarkText(preview)}<br />Kun placering. Ingen sidetekst eller billeder.</span>
      <button type="button" onClick={() => { draft.add(preview); setPreview(null) }}>
        {draft.mark ? 'Erstat i kladde' : 'Føj til kladde'}
      </button>
      <button type="button" onClick={() => setPreview(null)}>Annullér</button>
    </section>}
  </>
}
