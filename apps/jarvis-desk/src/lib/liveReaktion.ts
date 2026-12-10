/**
 * Bind den levende reaktion til den boble Desk faktisk viser.
 *
 * `react_to_message` sætter emojiet på brugerbeskeden og rapporterer dens
 * SERVER-id (`message-…`). Men Desk's egen optimistiske boble hedder
 * `u-<ts>` indtil turen er persisteret — og Desk henter ikke nye beskeder
 * mens dens egen strøm kører (`ChatView`: refreshMessages kaldes kun for
 * baggrunds-runs). Derfor matcher `liveReaktioner[server-id]` ingen lokal
 * besked under turen, og emojiet landede først ved tur-slut (Bjørn
 * 10/12-2026: «i desk lander den først når turen er slut»).
 *
 * Reglen er ikke en gætteværdi: en nøgle der ikke matcher nogen kendt
 * besked KAN kun være en besked Desk endnu ikke har fået server-id på.
 * Er der præcis én sådan, er den turens egen — ellers er den tvetydig,
 * og så vælger vi ingen frem for den forkerte.
 */
export function levendeReaktionForUkendtBesked(
  live: Record<string, string> | undefined,
  kendteIds: Iterable<string>,
): string | undefined {
  if (!live) return undefined
  const kendte = new Set(kendteIds)
  let fundet: string | undefined
  for (const [id, emoji] of Object.entries(live)) {
    if (kendte.has(id)) continue
    if (fundet !== undefined) return undefined  // to ukendte = tvetydigt
    fundet = emoji
  }
  return fundet
}
