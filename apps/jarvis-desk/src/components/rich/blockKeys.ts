/** Ny tæller pr. søskendeflok og render. To kald kan udgive samme fil,
 * og samme kald kan have flere ens referencer. Hold også frie id'er med
 * skilletegn adskilt fra delnumre i en opsplittet tekstblok. */
export function blockKeys() {
  const counts = new Map<string, number>()
  return (kind: string, id: string, toolId?: string) => {
    const base = JSON.stringify([kind, id, toolId ?? ''])
    const n = counts.get(base) ?? 0
    counts.set(base, n + 1)
    return base + ':' + n
  }
}
