import { roundNote } from '../../lib/evidenceIdentity'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { linkKey, type SourceRequest } from '../../contexts/SourceLibrary'
import { ChevronRight, Copy } from 'lucide-react'
import type { SourceEvidence } from '../../lib/environmentEvidence'
import { SourceOrigin } from './RecordedSources'
import { useDomainFolds } from './useDomainFolds'

export function EnvironmentSources({ sources, open, request, preferenceScope }: {
  preferenceScope?: string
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
  const folds = useDomainFolds(preferenceScope)
  const [dismissed, dismiss] = useState<SourceRequest>()
  const reveal = request && request !== dismissed && groups.some(([, items]) => items.has(request.key))
    ? request : undefined
  const target = useRef<HTMLButtonElement>(null)
  useLayoutEffect(() => {
    if (!reveal) return
    target.current?.focus({ preventScroll: true })
    target.current?.scrollIntoView?.({ block: 'nearest' })
  }, [reveal])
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
          <span className="miljoe-filnavn">{items.size > 1 ? item.url : host}{roundNote(item.round)}</span>
        </button> : <span className="miljoe-filnavn" title={item.url}>{item.url}</span>}
        <button type="button" className="desk-head-btn" title="Kopiér link"
          aria-label={'Kopiér ' + item.url} onClick={() => void copy(item.url)}><Copy size={13} /></button>
        </div>
        <SourceOrigin message={item.message} at={item.at} run={item.run} />
      </div>)
      const selected = !!reveal && items.has(reveal.key)
      const expanded = selected || folds.isOpen(host)
      return items.size === 1 ? links[0] : <details key={host} className="env-domain" open={expanded}>
        <summary onClick={event => {
          event.preventDefault()
          if (selected) dismiss(reveal)
          folds.change(host, !expanded)
        }}><ChevronRight size={13} aria-hidden />{host} · {items.size}</summary>
        {links}
      </details>
    })}
    {notice && <span role="status">{notice}</span>}
  </div>
}
