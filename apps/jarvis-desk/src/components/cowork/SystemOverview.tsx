import type { ApiConfig } from '../../lib/api'
import { getCentralRealtime } from '../../lib/api'
import { usePollWhenVisible } from '../../hooks/usePollWhenVisible'

/** Ét begrænset snapshot, kun mens overblikket vises. */
export function SystemOverview({ config }: { config?: ApiConfig }) {
  const { data, loading, error, refresh } = usePollWhenVisible(() => getCentralRealtime(config!), 30_000, !!config)
  const incidents = Array.isArray(data?.incidents) ? data.incidents : null
  const breakers = Array.isArray(data?.open_breakers) ? data.open_breakers : null
  const status = !data || error ? 'Ukendt' : data.status === 'green' ? 'Alt vel' : data.status === 'yellow' ? 'Opmærksomhed' : data.status === 'red' ? 'Hændelser' : 'Ukendt'
  return <section className="system-status-summary" aria-label="Centralens overblik">
    <div className="system-status-summary-head"><div><h2>Centralens tilstand</h2><strong>{status}</strong></div><button type="button" onClick={refresh} disabled={!config}>Opdater</button></div>
    {!config ? <p>Ingen forbindelse er konfigureret.</p> : error ? <p role="status">Kunne ikke hente Centralens status. {data ? 'Tidligere data kan være forældede.' : ''}</p> : loading && !data ? <p>Henter status…</p> : null}
    {data && !error && <><p>{incidents ? `${incidents.length} hændelser` : 'Hændelser ukendt'} · {breakers ? `${breakers.length} åbne afbrydere` : 'Afbrydere ukendt'}</p>
      {incidents && incidents.length > 0 && <ul>{incidents.slice(0, 3).map((incident, i) => <li key={`${incident.cluster}-${incident.nerve}-${incident.ts}-${i}`}>{incident.message || `${incident.cluster} / ${incident.nerve}`}</li>)}</ul>}
    </>}
  </section>
}
