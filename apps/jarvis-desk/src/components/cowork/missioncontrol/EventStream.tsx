import { useEffect, useState } from 'react'
import type { ApiConfig } from '../../../lib/api'
import { subscribeWorkRefresh } from '../../../lib/workEvents'
import { getMcEvents, type McEvent } from '../../../lib/missionControlApi'

const FAMILIES = ['alle', 'runtime', 'tool', 'approvals', 'cost', 'channel', 'incident'] as const
type Family = typeof FAMILIES[number]

/** Live hændelsesfeed (projektion fra eventbus). Filtrerbar pr. familie. Opdateres ved relevante hændelser med periodisk fallback. Read-only observabilitet. */
export function EventStream({ config }: { config: ApiConfig | undefined }) {
  const [family, setFamily] = useState<Family>('alle')
  const [events, setEvents] = useState<McEvent[]>([])

  // EN ENKELT fejlet poll er ikke en fejl (21/9-2026). Strømmen henter hvert
  // periodisk, og at blanke visningen ved første hikke ville gøre panelet
  // urolig at se på. Men en VEDVARENDE fejl skal frem — ellers står der bare
  // gamle hændelser og ser friske ud. Tre i træk er vedvarende fejl;
  // det er en afbrydelse, ikke et hikke.
  const [fejlIStrib, setFejlIStrib] = useState(0)

  useEffect(() => {
    if (!config) return
    let alive = true
    let inFlight = false
    let pending = false
    const load = () => {
      if (inFlight) { pending = true; return }
      inFlight = true
      getMcEvents(config, 60, family === 'alle' ? undefined : family)
        .then((e) => { if (alive) { setEvents(e); setFejlIStrib(0) } })
        .catch(() => { if (alive) setFejlIStrib((n) => n + 1) })
        .finally(() => { inFlight = false; if (pending && alive && document.visibilityState !== 'hidden') { pending = false; load() } })
    }
    const visibleLoad = () => { if (document.visibilityState !== 'hidden') load() }
    visibleLoad()
    const id = setInterval(visibleLoad, 30_000)
    document.addEventListener('visibilitychange', visibleLoad)
    const off = subscribeWorkRefresh(config, visibleLoad,
      family === 'alle' ? ['*'] : [family], 3000)
    return () => { alive = false; clearInterval(id); document.removeEventListener('visibilitychange', visibleLoad); off() }
  }, [config, family])

  return (
    <div className="mc-events">
      <div className="mc-filters">
        {FAMILIES.map((f) => (
          <button key={f} type="button" className={`mc-filter ${family === f ? 'active' : ''}`} onClick={() => setFamily(f)}>
            {f}
          </button>
        ))}
      </div>
      {fejlIStrib >= 3 ? (
        <div className="cowork-empty">
          Hændelserne kunne ikke hentes — de viste er fra sidste gang det lykkedes.
        </div>
      ) : events.length === 0 ? (
        <div className="cowork-empty">Ingen hændelser</div>
      ) : (
        <div className="mc-event-list">
          {events.slice().reverse().map((e, i) => (
            <div key={e.id ?? i} className="mc-event-row">
              <span className="mc-event-fam">{e.family || '—'}</span>
              <span className="mc-event-kind mc-mono">{e.kind || ''}</span>
              <span className="mc-event-at">{e.created_at ? fmt(e.created_at) : ''}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function fmt(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString('da-DK', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return iso
  }
}
