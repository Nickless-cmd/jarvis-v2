import type { ApiConfig } from '../../lib/api'
import { getKontinuitet } from '../../lib/api'
import { usePollWhenVisible } from '../../hooks/usePollWhenVisible'
import {
  formatAlder, jobVisning, kildeLinje, leveringVisning, statusForklaring, type Tone,
} from '../../lib/kontinuitet'

const POLL_MS = 15_000
/** Fast etiketbredde, så værdierne i driftsblokken står på linje. */
const LABEL = { minWidth: 92, flex: 'none' } as const
const TONE_KLASSE: Record<Tone, string> = {
  ok: 'mk-tone-ok', advarsel: 'mk-tone-warn', daarlig: 'mk-tone-bad', umaalt: 'mk-tone-ukendt',
}

/** Kontinuitet mellem samtaler i Systemstatus (owner, skrivebeskyttet). Viser kilder og alder, huller, løfter,
 *  jobbets hjerteslag og levering. Det der ikke er målt står som «umålt», aldrig som 0. Intet privat indhold. */
export function Kontinuitet({ config }: { config?: ApiConfig }) {
  const { data, loading, error } = usePollWhenVisible(() => getKontinuitet(config!), POLL_MS, !!config)
  if (error) return <div className="jm-error">Kunne ikke hente kontinuiteten: {error}</div>
  if (!data) return <div className="jm-dim">{loading ? 'Henter…' : 'Ingen data.'}</div>
  const forklaring = statusForklaring(data)
  const job = jobVisning(data.runtime)
  if (forklaring) {
    return (
      <>
        <div className="jm-dim" role="status">{forklaring}</div>
        <div className="jm-feed"><div className="jm-feed-row">
          <span className="jm-dim" style={LABEL}>Job</span><span className={TONE_KLASSE[job.tone]}>{job.tekst}</span>
        </div></div>
      </>
    )
  }
  const levering = leveringVisning(data.pending_delivery)
  const cov = data.coverage ?? { gaps: 0, open: 0 }
  const kilder = data.sources ?? []
  const episoder = data.episodes ?? { open: 0, closed: 0, recent: [] }
  const loefter = data.obligations ?? []
  const handoff = data.sections?.handoff
  const lokalt = data.local_response
  return (
    <>
      <div className="jm-section-sub">
        Revision {data.revision ?? '—'} · {formatAlder(data.age_s)} gammel · {cov.gaps} huller ({cov.open} åbne) ·{' '}
        {loefter.length} løfter · {data.omitted?.optional_groups ?? 0} udeladte grupper
      </div>
      <div className="jm-feed" aria-label="Kilder">
        {kilder.length === 0 && <div className="jm-feed-row jm-dim">Ingen kilder med målt dækning endnu.</div>}
        {kilder.map((k) => (
          <div key={k.source} className="jm-feed-row">
            <span className={`jm-dot ${k.enabled ? 'on' : 'off'}`} title={k.enabled ? 'tændt' : 'slukket'} />
            <b>{k.source}</b>
            <span className="jm-dim">{kildeLinje(k)}</span>
            {!k.enabled && <span className="mk-tone-warn">slukket</span>}
          </div>
        ))}
      </div>
      <div className="jm-feed" aria-label="Episoder">
        <div className="jm-feed-row jm-dim">
          Episoder: {episoder.open} åbne · {episoder.closed} lukkede
        </div>
        {episoder.recent.map((e) => (
          <div key={`${e.subject}-${e.opened_at}`} className="jm-feed-row">
            <span className={`jm-dot ${e.closed_at ? 'off' : 'on'}`} />
            <b>{e.subject}</b>
            <span className={e.closed_at ? 'jm-dim' : 'mk-tone-warn'}>
              {e.closed_at ? `${e.opened_at} → ${e.closed_at}` : `åben siden ${e.opened_at}`}
            </span>
          </div>
        ))}
      </div>
      <div className="jm-feed" aria-label="Drift">
        <div className="jm-feed-row"><span className="jm-dim" style={LABEL}>Job</span>
          <span className={TONE_KLASSE[job.tone]}>{job.tekst}</span></div>
        <div className="jm-feed-row"><span className="jm-dim" style={LABEL}>Levering</span>
          <span className={TONE_KLASSE[levering.tone]}>{levering.tekst}</span></div>
        <div className="jm-feed-row"><span className="jm-dim" style={LABEL}>Handoff-blok</span>
          <span>{handoff?.on ? 'til' : `fra${handoff?.reason ? ` (${handoff.reason})` : ''}`}</span></div>
        <div className="jm-feed-row"><span className="jm-dim" style={LABEL}>Lokalt svar</span>
          <span>{lokalt?.available ? 'muligt' : `ikke muligt${lokalt?.reason ? ` (${lokalt.reason})` : ''}`}</span></div>
        <div className="jm-feed-row"><span className="jm-dim" style={LABEL}>Tid</span>
          <span className={data.time?.measured ? '' : 'mk-tone-ukendt'}>
            {data.time?.measured ? `${data.time.n} forsøg · størst: ${data.time.largest ?? '—'}` : 'umålt'}
          </span></div>
      </div>
      {loefter.length > 0 && (
        <div className="jm-feed" aria-label="Løfter">
          {loefter.map((o) => (
            <div key={o.ref} className="jm-feed-row">
              <b>{o.ref}</b><span className="jm-dim">udførelse: {o.execution ?? '—'} · gennemgang: {o.review ?? '—'}</span>
            </div>
          ))}
        </div>
      )}
    </>
  )
}
