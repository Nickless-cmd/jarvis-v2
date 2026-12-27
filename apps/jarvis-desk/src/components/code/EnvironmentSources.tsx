import { useEffect, useMemo, useRef, useState } from 'react'
import { linkKey, type SourceRequest } from '../../contexts/SourceLibrary'
import { ChevronRight, Copy } from 'lucide-react'
import type { SourceEvidence } from '../../lib/environmentEvidence'
import { SourceOrigin } from './RecordedSources'

export function EnvironmentSources({ sources, open, request }: {
  request?: SourceRequest
  sources: SourceEvidence[]
  open?: (source: SourceEvidence) => void
}) {
  const groups = useMemo(() => {
    const byHost = new Map<string, Map<string, SourceEvidence>>()
    for (const source of sources) {
      const group = byHost.get(source.domaene) ?? new Map<string, SourceEvidence>()
      group.set(linkKey(source), source)
      byHost.set(source.domaene, group)
    }
    return [...byHost]
  }, [sources])
  const [notice, setNotice] = useState('')
  const target = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!request) return
    const frame = requestAnimationFrame(() => {
      const domain = target.current?.closest('details')
      if (domain) domain.open = true
      target.current?.focus({ preventScroll: true })
      target.current?.scrollIntoView?.({ block: 'nearest' })
    })
    return () => cancelAnimationFrame(frame)
  }, [request])
  const copy = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url)
      setNotice('Link kopieret')
    } catch { setNotice('Kunne ikke kopiere linket') }
  }
  return <div className="miljoe-kilder-blok">
    {groups.map(([host, items]) => {
      const links = [...items].map(([key, item]) => <div key={key}>
        <div className="env-url">
        {open ? <button type="button" className="miljoe-fil-btn" title={item.url} onClick={() => open(item)}
          ref={key === request?.key ? target : undefined}>
          <span className="miljoe-filnavn">{items.size > 1 ? item.url : host}</span>
        </button> : <span className="miljoe-filnavn" title={item.url}>{item.url}</span>}
        <button type="button" className="desk-head-btn" title="Kopiér link"
          aria-label={'Kopiér ' + item.url} onClick={() => void copy(item.url)}><Copy size={13} /></button>
        </div>
        <SourceOrigin message={item.message} at={item.at} run={item.run} />
      </div>)
      return items.size === 1 ? links[0] : <details key={host} className="env-domain">
        <summary><ChevronRight size={13} aria-hidden />{host} · {items.size}</summary>
        {links}
      </details>
    })}
    {notice && <span role="status">{notice}</span>}
  </div>
}
