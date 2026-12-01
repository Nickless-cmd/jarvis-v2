/** Hvilken working-step-crossfade bruger den aktive rundelinje i Code Mode? Standard er den FINJUSTEREDE (`organisk`, godkendt visuelt 1/12-2026) og kræver
 *  intet tilvalg i produktion. `localStorage['jarvis-desk:titel-crossfade'] === 'original'` er KUN et test-/regressionsværktøj (den visuelle prøveside
 *  sætter det for at sammenligne med den oprindelige); produktionen sætter det aldrig. Chat Mode og øvrige anvendelser af `TitelCrossfade` bruger
 *  fortsat `original` (komponentens egen standard). */
export const TITEL_VARIANT_KEY = 'jarvis-desk:titel-crossfade'
export type TitelVariant = 'original' | 'organisk'
export function laesTitelVariant(): TitelVariant {
  try { return globalThis.localStorage?.getItem(TITEL_VARIANT_KEY) === 'original' ? 'original' : 'organisk' } catch { return 'organisk' }
}
