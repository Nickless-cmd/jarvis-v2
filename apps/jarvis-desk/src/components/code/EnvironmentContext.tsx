import { useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import type { ContextSummary } from '../../hooks/useContextSummary'
import type { useEnvironmentFolds } from './useEnvironmentFolds'
import './environmentContext.css'

type Folds = ReturnType<typeof useEnvironmentFolds>
export type ContextItem = { kind: 'files' | 'sources'; name: string }

function kontekstProcent(brugt: number, loft: number): number | null {
  if (!loft || loft <= 0) return null
  if (brugt <= 0) return 0
  return Math.min(100, Math.round((brugt / loft) * 100))
}

function fmtTokens(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return '0'
  if (n >= 1_000_000) {
    const m = n / 1_000_000
    return m >= 10 || Math.abs(m - Math.round(m)) < 0.05 ? `${Math.round(m)}M` : `${m.toFixed(1)}M`
  }
  if (n >= 1000) {
    const k = n / 1000
    return k >= 100 || Math.abs(k - Math.round(k)) < 0.05 ? `${Math.round(k)}K` : `${k.toFixed(1)}K`
  }
  return String(Math.round(n))
}

function fmtPct(part: number, total: number): string {
  if (!total || total <= 0 || part <= 0) return '0%'
  const p = (part / total) * 100
  return `${p.toFixed(1)}%`
}

function relativeTimeAgo(iso?: string): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (!Number.isFinite(t)) return ''
  const diffMin = Math.max(0, Math.round((Date.now() - t) / 60_000))
  if (diffMin < 1) return 'just now'
  if (diffMin < 60) return `${diffMin}m ago`
  const h = Math.round(diffMin / 60)
  if (h < 24) return `${h} ${h === 1 ? 'hour' : 'hours'} ago`
  const d = Math.round(h / 24)
  return `${d} ${d === 1 ? 'day' : 'days'} ago`
}

export function EnvironmentContext({
  summary, folds, onSelect, komprimerVed, kontekstTokens, overheadTokens, modelWindow,
  compacting, onManualCompact, lastCompactAt,
}: {
  summary: ContextSummary
  folds: Folds
  onSelect: (item: ContextItem) => void
  komprimerVed: number
  kontekstTokens: number
  overheadTokens: number
  modelWindow: number
  compacting: boolean
  onManualCompact?: () => void
  lastCompactAt: string
}) {
  const { read, toggle } = folds
  const contextOpen = read('context')
  // Beregn kontekst-tal fra faktiske data.
  const denom = komprimerVed > 0 ? komprimerVed : (modelWindow > 0 ? modelWindow : 0)
  const totalUsed = Math.max(0, kontekstTokens) + Math.max(0, overheadTokens)
  const pct = kontekstProcent(kontekstTokens, denom)
  const pctClass = pct === null ? '' : pct >= 85 ? ' is-high' : pct >= 70 ? ' is-mid' : ''
  const freeTokens = denom > 0 ? Math.max(0, denom - totalUsed) : 0
  const untilCompact = komprimerVed > 0 ? Math.max(0, komprimerVed - kontekstTokens) : 0
  const msgPct = denom > 0 ? Math.min(100, (Math.max(0, kontekstTokens) / denom) * 100) : 0
  const overheadPct = denom > 0 ? Math.min(100 - msgPct, (Math.max(0, overheadTokens) / denom) * 100) : 0

  return (
    <section className="miljoe-sec">
      <button
        type="button"
        className="miljoe-sec-toggle"
        aria-expanded={contextOpen}
        onClick={() => toggle('context')}
      >
        <span className="miljoe-navn">Context</span>
        {contextOpen
          ? <ChevronDown size={13} className="miljoe-pil" aria-hidden="true" />
          : <ChevronRight size={13} className="miljoe-pil" aria-hidden="true" />}
        {!contextOpen && (
          <span className="miljoe-ctx-compact">
            <span className="miljoe-vaerdi">{pct === null ? '—' : `${pct}%`}</span>
            <span className="miljoe-ctx-pill" role="presentation">
              <span
                className={`miljoe-ctx-pill-fill${pctClass}`}
                style={{ width: `${pct ?? 0}%` }}
              />
            </span>
          </span>
        )}
      </button>

      {contextOpen && (
        <div className="miljoe-ctx-body">
          <div className="miljoe-ctx-summary">
            <span className="miljoe-ctx-used">{pct === null ? '—' : `${pct}% used`}</span>
            <span className="miljoe-ctx-ratio">
              {denom > 0 ? `${fmtTokens(totalUsed)} / ${fmtTokens(denom)}` : fmtTokens(totalUsed)}
            </span>
          </div>

          <div className="miljoe-ctx-segbar" role="presentation">
            {msgPct > 0 && (
              <span className="miljoe-seg is-msg" style={{ width: `${msgPct}%` }} />
            )}
            {overheadPct > 0 && (
              <span className="miljoe-seg is-sys" style={{ width: `${overheadPct}%` }} />
            )}
          </div>

          <div className="miljoe-ctx-autoline">
            <span className="miljoe-ctx-autolabel">Auto-compact at</span>
            <span className="miljoe-ctx-autoval">{komprimerVed > 0 ? `Auto (${fmtTokens(komprimerVed)})` : 'Auto'}</span>
          </div>
          <p className="miljoe-ctx-desc">
            Lower uses less of your limit. Jarvis summarizes older messages at the threshold.
          </p>

          <ul className="miljoe-ctx-list">
            <li className="miljoe-ctx-row">
              <span className="miljoe-swatch is-msg" aria-hidden="true" />
              <span className="miljoe-ctx-cat">Messages</span>
              <span className="miljoe-ctx-tok">{fmtTokens(kontekstTokens)}</span>
              <span className="miljoe-ctx-pct">{fmtPct(kontekstTokens, denom)}</span>
            </li>
            {overheadTokens > 0 && (
              <li className="miljoe-ctx-row">
                <span className="miljoe-swatch is-sys" aria-hidden="true" />
                <span className="miljoe-ctx-cat">System &amp; tools</span>
                <span className="miljoe-ctx-tok">{fmtTokens(overheadTokens)}</span>
                <span className="miljoe-ctx-pct">{fmtPct(overheadTokens, denom)}</span>
              </li>
            )}
          </ul>

          {denom > 0 && (
            <ul className="miljoe-ctx-list miljoe-ctx-list-gap">
              <li className="miljoe-ctx-row">
                <span className="miljoe-swatch is-free" aria-hidden="true" />
                <span className="miljoe-ctx-cat">Free space</span>
                <span className="miljoe-ctx-tok">{fmtTokens(freeTokens)}</span>
                <span className="miljoe-ctx-pct">{fmtPct(freeTokens, denom)}</span>
              </li>
            </ul>
          )}

          <ContextList summary={summary} folds={folds} onSelect={onSelect} />

          <div className="miljoe-ctx-footer">
            <span className="miljoe-ctx-until">
              {komprimerVed > 0 ? `${fmtTokens(untilCompact)} until auto-compact` : 'Auto-compact ready'}
            </span>
            {onManualCompact && (
              <button
                type="button"
                className="miljoe-compact-btn"
                disabled={compacting || !!summary.unavailable}
                onClick={onManualCompact}
              >
                {compacting ? 'Compacting…' : 'Compact session'}
              </button>
            )}
          </div>

          {lastCompactAt && (
            <div className="miljoe-ctx-compacted">Compacted {relativeTimeAgo(lastCompactAt)}</div>
          )}
        </div>
      )}
    </section>
  )
}

function ContextList({ summary, folds, onSelect }: {
  summary: ContextSummary
  folds: Folds
  onSelect: (item: ContextItem) => void
}) {
  const { unavailable, data, loading, failed, retry } = summary
  if (unavailable) return <p className="miljoe-ctx-desc">{unavailable}</p>
  const status = loading ? 'Henter kontekst…' : failed ? 'Kunne ikke hente kontekst.' : ''
  return <>
    {status && <div role="status" className="miljoe-ctx-desc">
      {status} {data?.har_data && 'Viser senest kendte måling. '}
      {failed && !loading && <button type="button" className="miljoe-compact-btn" onClick={retry}>Prøv igen</button>}
    </div>}
    {data?.har_data ? <div className="miljoe-ctx-subs">
      <div className="miljoe-ctx-desc">{status ? 'Senest kendte måling' : 'Sidste målte tur'} · {data.tegn.toLocaleString('da-DK')} tegn · {data.dele} dele</div>
      <ContextGroup kind="files" names={data.filer} folds={folds} onSelect={onSelect} />
      <ContextGroup kind="sources" names={data.kilder} folds={folds} onSelect={onSelect} />
      <ContextGroup kind="omitted" names={data.udeladt} folds={folds} onSelect={onSelect} />
    </div> : !status && <p className="miljoe-ctx-desc">Ingen måling tilgængelig for denne samtale.</p>}
  </>
}

const groups = {
  files: { title: 'Filer', label: 'filer', limit: 12 },
  sources: { title: 'Kontekstkilder', label: 'kilder', limit: 14 },
  omitted: { title: 'Udeladt', label: 'udeladte', limit: 12 },
}

function ContextGroup({ kind, names, folds, onSelect }: {
  kind: keyof typeof groups
  names: string[]
  folds: Folds
  onSelect: (item: ContextItem) => void
}) {
  const [all, expand] = useState(false)
  if (!names.length) return null
  const open = folds.read(kind)
  const { title, label, limit } = groups[kind]
  return <div className="miljoe-ctx-sub">
    <button type="button" className="miljoe-ctx-subbtn" aria-expanded={open} onClick={() => folds.toggle(kind)}>
      {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
      <span>{title}</span>
      <span className="miljoe-ctx-subcnt">{names.length}</span>
    </button>
    {open && <div className="miljoe-ctx-chips">
      {(all ? names : names.slice(0, limit)).map((name, i) => kind === 'omitted'
        ? <span key={i} className="miljoe-ctx-chip context-name">{name}</span>
        : <button type="button" key={i} title={name} className="miljoe-ctx-chip context-name"
            aria-label={`Vis ${name} i Kilder`} onClick={() => onSelect({ kind, name })}>{name}</button>)}
      {names.length > limit && <button type="button" className="miljoe-ctx-subbtn" aria-expanded={all}
        onClick={() => expand(v => !v)}>{all ? 'Vis færre' : `Vis alle ${names.length} ${label}`}</button>}
    </div>}
  </div>
}

// /workbench/context returns names only. A matching filename in an older
// message would not establish that the same contents were used here.
export function ContextSource({ item, stale }: { item: ContextItem; stale: boolean }) {
  const target = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const row = target.current
    if (!row) return
    row.focus({ preventScroll: true })
    // Chromium can leave a partly hidden heading above an already visible
    // row with "nearest". Align explicitly only when the heading is clipped.
    const heading = row.previousElementSibling
    const panel = row.closest('.miljoe')
    const clipped = heading && panel && heading.getBoundingClientRect().top < panel.getBoundingClientRect().top
    row.scrollIntoView?.({ block: clipped ? 'start' : 'nearest' })
  }, [item])
  const label = item.kind === 'files' ? 'Kontekstfil' : 'Kontekstkilde'
  return <div role="group" className="context-source" ref={target} tabIndex={-1}
    aria-label={`${label} · ${item.name}`}>
    <small>{label} · {stale ? 'senest kendte måling' : 'sidste målte tur'}</small>
    <div>{item.name}</div>
    <small>Kun navnet er gemt i kontekstmålingen.</small>
  </div>
}
