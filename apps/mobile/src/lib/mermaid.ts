/**
 * Mermaid på mobilen — serveren tegner, telefonen viser et billede.
 *
 * Desk tegner ```mermaid selv med mermaid.js. Mobilen har ingen renderer,
 * og dens WebView er fail-closed (ubevist native grænse, se
 * WidgetFlade.tsx) — et diagram må ikke være grunden til at åbne den.
 * I stedet rendrer serveren (`POST /api/mermaid/render`, samme chromium-
 * vej som `render_mermaid`-værktøjet) og sender et PNG tilbage.
 *
 * Prisen er den samme ærlige handel som værktøjets: et billede kan ikke
 * klikkes og teksten kan ikke markeres. Til gengæld virker det uden ny
 * native afhængighed, og et diagram der ikke kan tegnes falder tilbage
 * til rå kodeblok — aldrig en tom rude.
 */
import type { ApiConfig } from './types'
import { klientHoveder } from './apiClient'

export interface MermaidBillede {
  /** data:-URI klar til <Image>. */
  uri: string
  bredde: number
  hoejde: number
}

/** Modul-niveau som desks svgCache: overlever remounts uden nyt render.
 *  `null` = «denne kilde kan ikke tegnes» — så prøver vi ikke igen. */
const cache = new Map<string, MermaidBillede | null>()
const undervejs = new Map<string, Promise<MermaidBillede | null>>()

export function _nulstilMermaidCache(): void {
  cache.clear()
  undervejs.clear()
}

export function cachetMermaid(code: string): MermaidBillede | null | undefined {
  return cache.has(code) ? cache.get(code) : undefined
}

/**
 * Hent diagrammet som billede, eller `null` hvis det ikke kan tegnes.
 * Kaster aldrig: enhver fejl (netværk, 401, ugyldig kilde, server uden
 * chromium) er samme svar til kalderen — vis koden i stedet.
 */
export function hentMermaid(
  config: ApiConfig,
  code: string,
  fetchFn: typeof fetch = fetch,
): Promise<MermaidBillede | null> {
  const ramt = cachetMermaid(code)
  if (ramt !== undefined) return Promise.resolve(ramt)
  const iGang = undervejs.get(code)
  if (iGang) return iGang

  const p = (async (): Promise<MermaidBillede | null> => {
    try {
      const url = new URL('/api/mermaid/render', config.apiBaseUrl).toString()
      const res = await fetchFn(url, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          ...klientHoveder(),
          Authorization: `Bearer ${config.authToken}`,
        },
        body: JSON.stringify({ kilde: code }),
      })
      if (!res.ok) return null
      const data = (await res.json()) as {
        png_base64?: unknown
        bredde?: unknown
        hoejde?: unknown
      }
      if (typeof data.png_base64 !== 'string' || !data.png_base64) return null
      return {
        uri: `data:image/png;base64,${data.png_base64}`,
        bredde: typeof data.bredde === 'number' ? data.bredde : 0,
        hoejde: typeof data.hoejde === 'number' ? data.hoejde : 0,
      }
    } catch {
      return null
    }
  })().then((billede) => {
    cache.set(code, billede)
    undervejs.delete(code)
    return billede
  })
  undervejs.set(code, p)
  return p
}
