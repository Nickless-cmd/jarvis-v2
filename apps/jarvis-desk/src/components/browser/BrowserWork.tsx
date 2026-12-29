import { useEffect, useRef, useState } from 'react'
import { Square } from 'lucide-react'
import type { BrowserControl } from '../../lib/browserStream'
import { labels, paintPoint, type Activity } from '../../../electron/browserActivity'
import './browserWork.css'

const outcomes: Record<Activity['kind'], string> = {
  navigate: 'Navigation startet', read: 'Side læst', click: 'Klik udført', type: 'Tekst indtastet',
  submit: 'Formularhandling udført', screenshot: 'Skærmbillede taget', tabs: 'Faner fundet',
  switch: 'Fane skiftet', close: 'Fane lukket',
}

export function useBrowserWork(control: BrowserControl | null, suspended: boolean,
  tab: number | undefined, holder: React.RefObject<HTMLDivElement | null>) {
  const [work, report] = useState<Activity>()
  const pointCleanup = useRef<(() => void) | undefined>(undefined)
  const shown = useRef<Activity | undefined>(undefined)
  const version = !suspended && control?.mode === 'agent' ? control.version : undefined
  const active = version && work?.version === version ? work : undefined
  useEffect(() => {
    return () => { pointCleanup.current?.(); pointCleanup.current = undefined }
  }, [tab, version])
  useEffect(() => {
    if (!active || active === shown.current) return
    shown.current = active
    if (active.phase === 'busy' || active.phase === 'error') pointCleanup.current?.()
    const p = active.point
    if (p && p.tab === tab && holder.current) pointCleanup.current = paintPoint(holder.current, p.x, p.y)
  }, [active, holder, tab])
  useEffect(() => {
    if (!active) return
    // A disconnected producer cannot leave a permanent working indicator.
    const expiry = window.setTimeout(() => report(undefined), active.phase === 'busy' ? 35000 : 1800)
    return () => window.clearTimeout(expiry)
  }, [active])
  return { active, report }
}

export function WorkLabel({ event }: { event?: Activity }) {
  if (!event) return <>Jarvis styrer</>
  if (event.phase === 'error') return <>Browserhandling mislykkedes</>
  if (event.phase === 'done') return <>{outcomes[event.kind]}</>
  return <span className="browser-working"><i aria-hidden />Jarvis arbejder · {labels[event.kind]}</span>
}

export function StopBrowser({ stop, pending }: { stop: () => void; pending: boolean }) {
  return <button type="button" className="browser-stop" disabled={pending}
    aria-label="Stop browseren" title="Stop Jarvis i denne browser" onClick={stop}>
    <Square aria-hidden size={10} fill="currentColor" /> Stop
  </button>
}
