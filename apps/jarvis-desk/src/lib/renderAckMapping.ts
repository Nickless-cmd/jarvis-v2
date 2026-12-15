/** Map unchanged Markdown parts back to their UTF-16 offsets. Only separator
 * newlines may disappear. Ambiguous changes never produce render evidence. */
export function mapMarkdownParts(source: string, parts: readonly string[]): number[] | null {
  if (source.length > 1_000_000 || parts.length > 4096) return null
  const offsets: number[] = []
  let cursor = 0
  let total = 0
  for (const part of parts) {
    total += part.length
    if (!part || total > source.length) return null
    const at = source.indexOf(part, cursor)
    if (at < 0 || !/^\n*$/.test(source.slice(cursor, at))) return null
    offsets.push(at)
    cursor = at + part.length
  }
  return /^\n*$/.test(source.slice(cursor)) ? offsets : null
}
