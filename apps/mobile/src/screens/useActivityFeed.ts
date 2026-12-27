import { useCallback, useEffect, useState } from 'react'
import { fetchPresence, type Presence } from '../lib/companionClient'
import { hentNotifikationer, type Notifikation } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'

export function useActivityFeed(config: ApiConfig | null) {
  // Notifikations-feeden i Aktivitet-skærmen. `null` = endnu ikke hentet —
  // adskilt fra `[]` (hentet og tom, en god nyhed) og fra `notifFejl` (hentet
  // MISLYKKEDES — må aldrig ligne en tom liste). Samme tre tilstande som
  // desk's NotifikationsFeed.
  const [notifikationer, setNotifikationer] = useState<Notifikation[] | null>(null)
  const [notifFejl, setNotifFejl] = useState(false)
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
    const id = setInterval(tick, 60_000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [config])

  // Notifikations-feeden — POLL, ikke en levende WS-forbindelse (den fik desk
  // i forrige opgave; mobilen får sit eget signal i en senere opgave, se
  // releaseLytter.ts for mønsteret). Samme 8-sekunders kadence som desk's
  // klokke, så de to flader ikke driver fra hinanden.
  const hentNotifikationerNu = useCallback(() => {
    if (!config) return
    void hentNotifikationer(config)
      .then((f) => {
        setNotifikationer(f.poster)
        setNotifFejl(false)
      })
      .catch(() => setNotifFejl(true))
  }, [config])
  useEffect(() => {
    if (!config) return
    hentNotifikationerNu()
    const id = setInterval(hentNotifikationerNu, 8000)
    return () => clearInterval(id)
  }, [config, hentNotifikationerNu])

  return { presence, notifikationer, notifFejl, hentNotifikationerNu }
}
