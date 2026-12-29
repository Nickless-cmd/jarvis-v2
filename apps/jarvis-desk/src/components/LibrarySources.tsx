import { roundNote } from '../lib/evidenceIdentity'
import { useState } from 'react'
import { Globe } from 'lucide-react'
import { linkKey, useLibraryIndex } from '../contexts/SourceLibrary'
import { sourceDescription } from './code/RecordedSources'
import type { RecordedSource } from '../lib/recordedSources'

function keywords(item: RecordedSource['item']) {
  switch (item.kind) {
    case 'journal': return ['journalctl', item.call, item.text]
    case 'test': return ['rapport testrapport', item.log.id, item.log.text]
    case 'read': return [item.file.path, item.file.revision]
    case 'change': return [item.change.path]
    default: return []
  }
}

export function LibrarySources({ query, close }: { query: string; close: () => void }) {
  const index = useLibraryIndex()
  const [limit, setLimit] = useState(8)
  const [missing, setMissing] = useState(false)
  if (!index) return null
  const q = query.toLocaleLowerCase().trim()
  const rows = [
    ...index.records.map(r => ({
      ...sourceDescription(r.item), kind: 'record' as const, key: r.key,
      run: r.run, message: r.message, at: r.at, extra: keywords(r.item),
    })),
    ...index.sources.filter(s => s.message).map(s => ({
      kind: 'web' as const, key: linkKey(s), label: s.url + roundNote(s.round), Icon: Globe,
      run: s.run, message: s.message, at: s.at, extra: ['web', s.domaene],
    })),
  ].filter(row => !q || [row.label, row.run, row.message, ...row.extra].some(v => v?.toLocaleLowerCase().includes(q)))
  if (!rows.length && !missing) return null
  return <>
    <div className="search-gruppe">Kilder i denne samtale</div>
    {missing && <div role="status">Kilden er ikke længere tilgængelig.</div>}
    {rows.slice(0, limit).map(({ key, kind, message, run, label, Icon, at }) =>
      <button key={key} type="button" className="search-hit" onClick={() => {
        if (index.reveal(key, kind)) close()
        else setMissing(true)
      }}>
        <span className="search-hit-title"><Icon size={14} /> {label}</span>
        <span className="search-hit-snippet">
          {at && Number.isFinite(Date.parse(at)) && new Date(at).toLocaleString('da-DK') + ' · '}
          {run ? 'Tur ' + run : 'Besked ' + message}
        </span>
      </button>)}
    {rows.length > limit && <button className="index-link" type="button"
      onClick={() => setLimit(n => n + 12)}>Flere kilder · {rows.length - limit} tilbage</button>}
  </>
}
