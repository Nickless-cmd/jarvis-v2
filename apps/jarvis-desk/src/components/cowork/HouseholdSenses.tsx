import { useEffect, useState } from 'react'
import { apiFetch, type ApiConfig } from '../../lib/api'
import { isHouseholdRole } from '../../lib/householdViewer'
import type { WhoAmI } from '../../lib/apiTypes'
import { CategoryPage, CategorySection } from './CategoryPage'

// Et lokalt symbol pr. login, bruger og server. Ingen nøgler eller brugerdata i visningen.
type Viewer = { role: WhoAmI['role']; session: symbol } | null
type Summary = { session: symbol; count: number; minute: number | null }

function eligible(viewer: Viewer): viewer is NonNullable<Viewer> {
  return typeof viewer?.session === 'symbol' && isHouseholdRole(viewer.role)
}

/** Bearbejd et allerede autoriseret svar fra /companion/senses/summary uden at gemme indholdet. */
export function projectSenses(viewer: Viewer, response: unknown): Summary | null {
  if (!eligible(viewer) || !response || typeof response !== 'object') return null
  const { latest_minute: timestamp, count } = response as { latest_minute?: unknown; count?: unknown }
  if (typeof count !== 'number' || !Number.isSafeInteger(count) || count < 0) return null
  if (count === 0) return timestamp === null ? { session: viewer.session, count, minute: null } : null
  if (typeof timestamp !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:00\+00:00$/.test(timestamp)) return null
  const date = new Date(timestamp)
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 19) !== timestamp.slice(0, 19)) return null
  return { session: viewer.session, count, minute: date.getTime() }
}

export function HouseholdSenses({ viewer, summary }: { viewer: Viewer; summary: Summary | null }) {
  if (!eligible(viewer) || summary?.session !== viewer.session) return null
  const latest = summary.minute === null ? null : new Date(summary.minute)
  return (
    <CategoryPage title="Sansernes arkiv" description="Kun for husstanden">
      <CategorySection title="Seneste synsindtryk">
        {latest ? <>
          <time dateTime={latest.toISOString()}>
            {latest.toLocaleString('da-DK', { dateStyle: 'medium', timeStyle: 'short' })}
          </time>
          <p className="settings-hint">{summary.count} de seneste 30 dage</p>
        </> : <p>Ingen registrerede synsindtryk.</p>}
      </CategorySection>
    </CategoryPage>
  )
}

export function HouseholdPanel({ config, role, session }: NonNullable<Viewer> & { config: ApiConfig }) {
  const [result, setResult] = useState<{ session: symbol; summary: Summary | null }>()
  useEffect(() => {
    if (!eligible({ role, session }) || !config.authToken) return
    let pending: AbortController | undefined
    const refresh = () => {
      pending?.abort()
      setResult(undefined)
      if (document.hidden) return
      const controller = new AbortController()
      pending = controller
      const finish = (data: unknown) => {
        if (!controller.signal.aborted) setResult({ session, summary: projectSenses({ role, session }, data) })
      }
      void apiFetch<unknown>(config, '/companion/senses/summary', {
        cache: 'no-store', retries: 0, signal: controller.signal,
      }).then(finish, () => finish(null))
    }
    refresh()
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      pending?.abort()
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [config, role, session])

  if (!eligible({ role, session }) || !config.authToken) return null
  if (result?.session !== session) return <p role="status">Henter oversigt…</p>
  if (!result.summary) return <p role="status">Visningen er ikke tilgængelig.</p>
  return <HouseholdSenses viewer={{ role, session }} summary={result.summary} />
}
