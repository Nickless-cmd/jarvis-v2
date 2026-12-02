/** Paletten ind i widget-dokumentet. Samme besked og samme nøgler som Desk
 *  (`apps/jarvis-desk/src/lib/widgetPalet.ts`) og som dokumentets lytter i
 *  `core/services/widget_dokument.py`. To kopier — ret BEGGE. */
export const WIDGET_PALET_NOEGLER = [
  '--accent', '--accent-text', '--on-accent', '--fg', '--fg-2', '--bg', '--bg-2', '--line',
] as const

export interface PaletFarver {
  accent: string
  accentText: string
  onAccent: string
  fg1: string
  fg2: string
  bg0: string
  bg2: string
  line: string
}

/** Kun farvestrenge fra den faste nøgleliste — aldrig token, data eller samtale.
 *  Det er derfor sikkert at sende til en WebView med uigennemsigtig origin. */
export function byggWidgetPalet(c: PaletFarver): string {
  return JSON.stringify({
    type: 'jarvis-palet',
    vaerdier: {
      '--accent': c.accent,
      '--accent-text': c.accentText,
      '--on-accent': c.onAccent,
      '--fg': c.fg1,
      '--fg-2': c.fg2,
      '--bg': c.bg0,
      '--bg-2': c.bg2,
      '--line': c.line,
    },
  })
}
