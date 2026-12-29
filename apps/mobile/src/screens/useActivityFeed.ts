import { AppState } from 'react-native'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { fetchPresence, type Presence } from '../lib/companionClient'
import { hentNotifikationer, type Notifikation } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'

export function useActivityFeed(config: ApiConfig | null) {
  // Notifikations-feeden i Aktivitet-skærmen. `null` = endnu ikke hentet —
  // adskilt fra `[]` (hentet og tom, en god nyhed) og fra `notifFejl` (hentet
  // MISLYKKEDES — må aldrig ligne en tom liste). Samme tre tilstande som
  // desk's NotifikationsFeed.
  // A new login must not inherit the previous headline, even for one frame.
  // Callbacks retained by an old detail view cannot restart its poll.
  const scope = useMemo(() => ({ active: false, requested: 0, applied: 0 }), [config])
  const [feed, setFeed] = useState<{
    scope: typeof scope
    posts: Notifikation[] | null
    error: boolean
  }>()
  const notifikationer = feed?.scope === scope ? feed.posts : null
  const notifFejl = feed?.scope === scope && feed.error
  // Livstegn. Hentes ved opstart og hvert minut — hjerteslaget slår ~hvert
  // 15. minut, så tættere polling ville kun koste strøm uden at vise mere.
  const [presence, setPresence] = useState<Presence>({ state: 'unknown' })
  useEffect(() => {
    if (!config) return
    let cancelled = false
    const tick = () => {
      void fetchPresence(config).then((p) => {
        if (!cancelled) setPresence(p)
      })
    }
    tick()
    const id = setInterval(() => { if (AppState.currentState === 'active') tick() }, 60_000)
    const sub = AppState.addEventListener('change', state => { if (state === 'active') tick() })
    return () => {
      cancelled = true
      sub.remove()
      clearInterval(id)
    }
  }, [config])

  // Notifikations-feeden — POLL, ikke en levende WS-forbindelse (den fik desk
  // i forrige opgave; mobilen får sit eget signal i en senere opgave, se
  // releaseLytter.ts for mønsteret). Samme 8-sekunders kadence som desk's
  // klokke, så de to flader ikke driver fra hinanden.
  const hentNotifikationerNu = useCallback(() => {
    if (!config || !scope.active) return
    const seq = ++scope.requested
    const apply = (posts: Notifikation[] | null) => {
      if (!scope.active || seq <= scope.applied) return
      scope.applied = seq
      setFeed((previous) => ({
        scope,
        posts: posts ?? (previous?.scope === scope ? previous.posts : null),
        error: posts === null,
      }))
    }
    void hentNotifikationer(config)
      .then((f) => apply(Array.isArray(f.poster) ? f.poster : null))
      .catch(() => apply(null))
  }, [config, scope])
  useEffect(() => {
    if (!config) return
    scope.active = true
    hentNotifikationerNu()
    // Timeren må ikke bygge kø. Et manuelt træk kan stadig afløse et gammelt svar.
    const poll = () => {
      if (scope.requested === scope.applied) hentNotifikationerNu()
    }
    const id = setInterval(() => { if (AppState.currentState === 'active') poll() }, 8000)
    const sub = AppState.addEventListener('change', state => { if (state === 'active') poll() })
    return () => {
      sub.remove()
      scope.active = false
      scope.applied = scope.requested
      clearInterval(id)
    }
  }, [config, scope, hentNotifikationerNu])

  return { presence, notifikationer, notifFejl, hentNotifikationerNu }
}
