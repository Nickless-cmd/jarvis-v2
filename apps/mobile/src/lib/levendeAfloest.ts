/**
 * Er den levende tur allerede afløst af sin gemte bro-besked? (22/12-2026)
 *
 * `persistAssistantSnapshot` lægger den lokale gemte besked ind i sessionen (SessionContext, en almindelig
 * setState) og rydder BAGEFTER de levende blokke (StreamContext, et eksternt lager der renderes straks). Det er to
 * commits — og målt på telefonen står svaret derfor på ÉT billede to gange: den gemte besked OG den levende turs
 * rækker («Arbejdet ⌄ / Tænkte / Kørte run_code»), ~180 px for langt, som så falder tilbage (−153/−180 px i to billeder
 * ved turens slut).
 *
 * Så snart turen ikke længere kører og sidste besked er bro-kopien, er de levende blokke en dublet og tegnes ikke.
 */
export function erLevendeAfloest(
  messages: ReadonlyArray<{ role: string; clientStatus?: string }>,
  streamStatus: string,
): boolean {
  if (streamStatus === 'working' || streamStatus === 'reconnecting') return false
  const sidste = messages[messages.length - 1]
  return sidste?.role === 'assistant' && sidste.clientStatus === 'server_missing_keep_stream'
}
