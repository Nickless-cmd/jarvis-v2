/** Hvilken working-step-crossfade bruger den aktive rundelinje i Code Mode? Standard er den oprindelige (`original`); `organisk` er den finjusterede,
 *  tilvalgt via `localStorage['jarvis-desk:titel-crossfade']` (den visuelle prøveside sætter den). Ingen produktionsændring uden tilvalg. */
export const TITEL_VARIANT_KEY = 'jarvis-desk:titel-crossfade'
export type TitelVariant = 'original' | 'organisk'
export function laesTitelVariant(): TitelVariant {
  try { return globalThis.localStorage?.getItem(TITEL_VARIANT_KEY) === 'organisk' ? 'organisk' : 'original' } catch { return 'original' }
}
