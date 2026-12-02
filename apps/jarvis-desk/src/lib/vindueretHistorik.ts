/**
 * Vinduet over samtalens historik (2/12-2026).
 *
 * Profil af den rigtige app (`docs/audits/2026-12-02-render-profil.md`): en samtale på 483 beskeder blev mountet på én gang — 69.733 DOM-noder, 9.333 SVG-elementer,
 * 39.366 lyttere, 555 MB heap og en enkelt opgave på 993 ms ved indlæsning. `content-visibility: auto` holder layout billigt, men noderne, lytterne og React-træet
 * bliver stående. Her monteres kun de seneste `BASIS` beskeder; ældre hentes ind i `TRIN`-stykker når man ruller op mod toppen (eller klikker «Vis ældre»).
 *
 * Reglerne:
 *  - Vinduet er forankret i halen: kommer der nye beskeder, glider det med, så historikken ikke vokser af sig selv.
 *  - Udvider man (rulning/klik/rail-hop), FASTHOLDES toppen (`startId`), så det man har hentet ind ikke forsvinder igen når nye beskeder kommer.
 *  - Skift af samtale nulstiller vinduet.
 *  - Rullepositionen holdes: når der kommer indhold OVEN over det man kigger på, justeres `scrollTop` med forskellen i `scrollHeight` (browserens egen
 *    scroll-forankring er slået fra i `.transcript`, se `transcript-ydelse.css`).
 */
import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from 'react'

/** Beskeder der er monteret fra start (de seneste). */
export const VINDUE_BASIS = 60
/** Hvor mange ældre beskeder der hentes ind pr. udvidelse. */
export const VINDUE_TRIN = 40

/** Indeks for den første monterede besked. Rent regnestykke, så det kan testes uden React. */
export function vindueStart(ider: readonly string[], startId: string | null, basis = VINDUE_BASIS): number {
  const halen = Math.max(0, ider.length - basis)
  if (startId === null) return halen
  const i = ider.indexOf(startId)
  // Er den fastholdte top forsvundet (rewind, ny sessionsliste), falder vi tilbage til halen i stedet for at vise intet; ligger den efter halens start, gælder halen.
  return i < 0 ? halen : Math.min(i, halen)
}

export interface VindueretHistorik<T> {
  /** De beskeder der skal monteres. */
  synlige: readonly T[]
  /** Hvor mange ældre beskeder der ikke er monteret. */
  skjulte: number
  /** Hent de næste ældre beskeder ind. */
  visFlere: () => void
  /** Sørg for at en bestemt besked er monteret (rail-hop til en ældre besked). Returnerer om der blev udvidet. */
  sikrId: (id: string) => boolean
}

export function useVindueretHistorik<T extends { id: string }>(
  beskeder: readonly T[],
  sessionId: string | null | undefined,
  containerRef: RefObject<HTMLElement | null>,
  { basis = VINDUE_BASIS, trin = VINDUE_TRIN }: { basis?: number; trin?: number } = {},
): VindueretHistorik<T> {
  // Den fastholdte top hører til EN samtale: gemmes sammen med sessions-id'et, så et skift nulstiller uden en effekt (ingen blink med gammelt vindue).
  const [fast, setFast] = useState<{ sessionId: string | null | undefined; startId: string | null }>({ sessionId, startId: null })
  const startId = fast.sessionId === sessionId ? fast.startId : null
  const ider = beskeder.map((m) => m.id)
  const start = vindueStart(ider, startId, basis)

  // Scrollpositionen før en udvidelse, så den kan holdes bagefter (se `useLayoutEffect`).
  const foer = useRef<{ hoejde: number; top: number } | null>(null)
  const husk = () => {
    const c = containerRef.current
    if (c) foer.current = { hoejde: c.scrollHeight, top: c.scrollTop }
  }

  useLayoutEffect(() => {
    const f = foer.current
    const c = containerRef.current
    if (!f || !c) return
    foer.current = null
    const diff = c.scrollHeight - f.hoejde
    if (diff > 0) c.scrollTop = f.top + diff
  }, [start, containerRef])

  // Stabile funktioner: de læser det SENESTE vindue fra en ref, så observeren i `VisAeldre` ikke genskabes ved hver render (en ny observer melder straks igen).
  const nu = useRef({ beskeder, start, sessionId, trin })
  nu.current = { beskeder, start, sessionId, trin }

  const visFlere = useCallback(() => {
    const { beskeder: b, start: s, sessionId: sid, trin: t } = nu.current
    if (s <= 0) return
    husk()
    setFast({ sessionId: sid, startId: b[Math.max(0, s - t)]!.id })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const sikrId = useCallback((id: string) => {
    const { beskeder: b, start: s, sessionId: sid } = nu.current
    const i = b.findIndex((m) => m.id === id)
    if (i < 0 || i >= s) return false
    husk()
    setFast({ sessionId: sid, startId: b[Math.max(0, i - 2)]!.id })
    return true
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return { synlige: start === 0 ? beskeder : beskeder.slice(start), skjulte: start, visFlere, sikrId }
}
