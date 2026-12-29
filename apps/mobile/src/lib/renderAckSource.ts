/**
 * Render-ack: hvor står en `jarvis-ui`-flade i serverens strømblok?
 *
 * Serverens tilbud er adresseret som (block_index, start, end) — tegnpositioner i den RÅ tekst i ÉN strømblok. Mobilen samler flere tekstblokke til
 * én boble (`buildStreamingRows`), så hver boble bærer sine segmenter (`AckSegment`); en flades position i boblens tekst oversættes tilbage til
 * (strømindeks, position i blokken). Et span der krydser en segmentgrænse, eller en tekst som `enforceStructure` har ændret, har ingen sikker adresse
 * og kvitteres IKKE (ukendt er bedre end forkert).
 */
export interface AckSegment { index: number; from: number; len: number }
export interface AckSource { turn: string; segments: readonly AckSegment[] }
export interface FladeSpan { start: number; end: number; code: string }
export interface ResolvedSource { turn: string; blockIndex: number; start: number; end: number }

/** Alle KOMPLETTE (lukkede) ```jarvis-ui-hegn i `md`, med tegnpositioner. start = linjens begyndelse, end = slutningen af den lukkende linje. */
export function findFladeSpans(md: string): FladeSpan[] {
  const out: FladeSpan[] = []
  const lines: Array<{ text: string; offset: number }> = []
  let offset = 0
  for (const text of md.split('\n')) { lines.push({ text, offset }); offset += text.length + 1 }
  for (let i = 0; i < lines.length; i++) {
    const open = /^ {0,3}(`{3,}|~{3,})jarvis-ui(?:[ \t].*)?$/.exec(lines[i]!.text)
    if (!open) continue
    const fence = open[1]!
    for (let j = i + 1; j < lines.length; j++) {
      const t = lines[j]!.text
      const close = new RegExp(`^ {0,3}\\${fence[0]}{${fence.length},}[ \\t]*$`).test(t)
      if (!close) continue
      const innerStart = lines[i + 1]!.offset
      out.push({ start: lines[i]!.offset, end: lines[j]!.offset + t.length, code: md.slice(innerStart, lines[j]!.offset) })
      i = j
      break
    }
  }
  return out
}

/** Oversæt et span i boblens tekst til strømadresse. Nøjagtigt ét span med denne kode, ellers undefined. */
export function resolveSource(source: AckSource | null | undefined, md: string, content: string, code: string): ResolvedSource | undefined {
  if (!source || md !== content) return undefined
  const norm = (s: string) => s.replace(/\s+$/, '')
  const matches = findFladeSpans(md).filter(s => norm(s.code) === norm(code))
  if (matches.length !== 1) return undefined
  const span = matches[0]!
  const seg = source.segments.find(s => span.start >= s.from && span.end <= s.from + s.len)
  if (!seg) return undefined
  return { turn: source.turn, blockIndex: seg.index, start: span.start - seg.from, end: span.end - seg.from }
}
