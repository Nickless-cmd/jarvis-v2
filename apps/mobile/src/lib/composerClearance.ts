/**
 * Bundluft til chatlisten under den svævende composer.
 *
 * MessageList lægger selv en fast clearance (124 dp) til, som dækker
 * composerens hvileform (~96 dp) plus luft. Når composeren folder ud
 * (arbejdsform, vedhæftnings-chips), vokser den op over listen, og den
 * aktive runde-linje nederst forsvinder bag den — Bjørns observation
 * 27/12-2026. Derfor skal listen have den målte vækst oven i tastatur-
 * løftet, hver del talt én gang: tastatur (liftPadding) + vækst ud over
 * hvileformen. Hvileformen er allerede betalt af den faste clearance,
 * så den må ikke tælles igen.
 */
export const COMPOSER_REST_HEIGHT = 96

export function composerBottomInset(liftPadding: number, composerHeight: number): number {
  const growth = Math.max(0, Math.round(composerHeight) - COMPOSER_REST_HEIGHT)
  return Math.max(0, Math.round(liftPadding)) + growth
}
