import { useEffect, type RefObject } from 'react'

/** Nøglerne dokumentet (core/services/widget_dokument.py, PALET_NOEGLER) lytter
 *  på. Samme liste, samme rækkefølge — dokumentet ignorerer alt andet. */
export const WIDGET_PALET_NOEGLER = [
  '--accent', '--accent-text', '--on-accent', '--fg', '--fg-2', '--bg', '--bg-2', '--line',
] as const

export interface WidgetPaletBesked {
  type: 'jarvis-palet'
  vaerdier: Record<string, string>
}

/** Læs den AKTUELLE palet fra Desks egne tokens (tema + accent er allerede
 *  løst af CSS). Tomme værdier udelades, så dokumentets fallback står. */
export function laesWidgetPalet(root: HTMLElement = document.documentElement): WidgetPaletBesked {
  const cs = getComputedStyle(root)
  const vaerdier: Record<string, string> = {}
  for (const k of WIDGET_PALET_NOEGLER) {
    const v = cs.getPropertyValue(k).trim()
    if (v) vaerdier[k] = v
  }
  return { type: 'jarvis-palet', vaerdier }
}

/** Send paletten ind i en sandkasset iframe.
 *
 *  `targetOrigin: '*'` er nødvendigt: iframen er sandboxet uden
 *  `allow-same-origin`, så dens origin er uigennemsigtig ("null") og kan ikke
 *  navngives. Det er sikkert her fordi der KUN sendes farvestrenge (hex/rgb)
 *  fra en fast nøgleliste — aldrig tokens, data eller samtaleindhold. Selv hvis
 *  et andet dokument modtog beskeden, læste det kun brugerens accentfarve. */
export function sendWidgetPalet(win: Window | null | undefined): void {
  if (!win) return
  try {
    win.postMessage(laesWidgetPalet(), '*')
  } catch {
    /* iframen er væk — intet at sende til */
  }
}

/** Send paletten efter iframens `load` og igen når tema/accent ændres
 *  (`data-theme` / `data-accent` på <html>, sat af `applyTheme`). */
export function useWidgetPalet(iframe: RefObject<HTMLIFrameElement | null>, dep?: unknown): void {
  useEffect(() => {
    const el = iframe.current
    if (!el) return
    const send = () => sendWidgetPalet(el.contentWindow)
    el.addEventListener('load', send)
    const mo = new MutationObserver(send)
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-accent'] })
    // load kan allerede være sket (srcdoc sat før effekten kørte)
    send()
    return () => { el.removeEventListener('load', send); mo.disconnect() }
  }, [iframe, dep])
}
