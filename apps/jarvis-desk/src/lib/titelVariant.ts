/** Hvilken working-step-overgang bruger den aktive rundelinje i Code Mode? Standard er `glid` (sidelæns glid med fade, 2/12-2026: «working steps kommer i blink»).
 *  `localStorage['jarvis-desk:titel-crossfade']` kan sættes til `organisk` (den finjusterede crossfade, godkendt 1/12-2026) eller `original` — KUN som test-/regressions-
 *  værktøj (den visuelle prøveside); produktionen sætter det aldrig. Chat Mode og øvrige anvendelser af `TitelCrossfade` bruger fortsat `original` (komponentens egen standard). */
export const TITEL_VARIANT_KEY = 'jarvis-desk:titel-crossfade'
export type TitelVariant = 'original' | 'organisk' | 'glid'
export function laesTitelVariant(): TitelVariant {
  try {
    const v = globalThis.localStorage?.getItem(TITEL_VARIANT_KEY)
    return v === 'original' || v === 'organisk' ? v : 'glid'
  } catch { return 'glid' }
}
