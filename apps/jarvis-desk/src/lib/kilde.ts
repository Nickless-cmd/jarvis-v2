/** En læst kilde med alder. `data === null` betyder UKENDT — aldrig nul. */
export interface Kilde<T> { data: T | null; at: number | null; fejlet: boolean }

export const nyKilde = <T,>(): Kilde<T> => ({ data: null, at: null, fejlet: false })
export const kildeSvar = <T,>(data: T): Kilde<T> => ({ data, at: Date.now(), fejlet: false })
export const kildeFejl = <T,>(forrige: Kilde<T>): Kilde<T> => ({ ...forrige, fejlet: true })

/** Efter så længe uden et nyt svar er et tal forældet, selv uden en fejl. */
export const FORAELDET_MS = 45_000

export const kendt = (k: Kilde<unknown>) => k.data !== null
export const frisk = (k: Kilde<unknown>, nu = Date.now()) =>
  k.data !== null && !k.fejlet && k.at !== null && nu - k.at < FORAELDET_MS

export function alder(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 60) return `${s} sek`
  if (s < 3600) return `${Math.round(s / 60)} min`
  if (s < 86400) return `${Math.round(s / 3600)} t`
  return `${Math.round(s / 86400)} d`
}

/** Tekst til et tal der ikke er friskt; `undefined` når det er friskt. */
export function kildeNote(k: Kilde<unknown>, nu = Date.now()): string | undefined {
  if (frisk(k, nu)) return undefined
  if (k.data === null || k.at === null) return k.fejlet ? 'Kunne ikke hentes' : 'Henter…'
  return `Forældet · ${alder(nu - k.at)} gammel`
}
