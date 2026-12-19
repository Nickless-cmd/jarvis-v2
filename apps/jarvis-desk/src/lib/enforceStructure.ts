import { scanFences } from './fenceScanner'

/** Strukturel håndhævelse af Jarvis' output-format.
 *
 *  Baggrund: Jarvis følger ikke konsekvent markdown-konventioner — han skriver
 *  hele lister eller tabeller på én linje. Vi reparerer eksplicitte
 *  Markdown-markører lige før render, også mens svaret streamer.
 *
 *  Vi lader eksisterende markdownblokke og fenced code (backticks/tilder)
 *  være urørte. Kun flad prosa er kandidat til strukturel reparation.
 */

/** Split tekst i prosa og beskyttede code-fences, også når den sidste er åben. */
function splitProtected(md: string): Array<{ kind: 'text' | 'fence'; body: string }> {
  const out: Array<{ kind: 'text' | 'fence'; body: string }> = []
  let last = 0
  // 29/9-2026: regexen kendte kun lukkede ```-par; åbne og ~~~-fences
  // blev derfor omskrevet som prosa midt i en kodeblok.
  for (const span of scanFences(md)) {
    if (span.start > last) out.push({ kind: 'text', body: md.slice(last, span.start) })
    out.push({ kind: 'fence', body: md.slice(span.start, span.end) })
    last = span.end
  }
  if (last < md.length) out.push({ kind: 'text', body: md.slice(last) })
  return out
}

/** Eksisterende markdown-blokke er ikke kandidater til reparation af flad prosa. */
function isStructuredLine(line: string): boolean {
  return /^[ \t]/.test(line) || line.includes('|') || /^(?:[-*+](?:[ \t]|$)|\d{1,9}[.)][ \t]|>|#{1,6}[ \t])/.test(line)
}

function mapPlainLines(text: string, transform: (line: string) => string): string {
  return text.split('\n').map((line) => isStructuredLine(line) ? line : transform(line)).join('\n')
}

/** Jarvis skriver undertiden `**1 · Titel**` i stedet for `1. **Titel**`.
 * Kun linjestart tæller; citater og fed tekst midt i prosa er ikke lister. */
function boldNumberToList(text: string): string {
  return text.replace(
    /^([ \t]{0,3})\*\*(\d{1,3})[ \t]*·[ \t]+([^*\n]+)\*\*/gm,
    (_match, indent: string, number: string, title: string) => `${indent}${number}. **${title}**`,
  )
}

// ── Inline-markør-rekonstruktion (spejler core/services/markdown_structure.py) ──
// Jarvis emitterer ~50% af svar UDEN newlines: hele lister og afsnit på én linje
// med ` - ` inline. Fede etiketter er Markdown og bevares. Backend-normalizeren
// retter gemt tekst og kanaltekst, men
// klienten akkumulerer streaming-deltas live og reconciler ikke — så vi spejler
// samme logik her, så LIVE-visningen også bliver struktureret.

const INLINE_STATEMENT = /(?<=\S)[ \t]+(\*\*(?=[^*\n]*\s)[^*\n]{1,160}?[.!?]\*\*)[ \t]+(?=\S)/g
const INLINE_BULLET = /(?<=\S)[ \t]-[ \t](?=\S)/g

/** Flerords-`**sætning.**` midt i en linje → eget afsnit (ikke kort emphasis). */
function inlineStatementToParagraph(text: string): string {
  return text.replace(INLINE_STATEMENT, '\n\n$1\n\n')
}

/** Inline ATX-header `... : ## Header` midt i en linje → headeren på egen blok.
 *  2-6 hashes (undgår `C#`, `issue #5`) + content før + content efter. */
const INLINE_ATX = /(?<=\S)[ \t]+(#{2,6}[ \t]+)(?=\S)/g
function inlineAtxToBlock(text: string): string {
  return text.replace(INLINE_ATX, '\n\n$1')
}

function isBulletLine(line: string): boolean {
  const s = line.trimStart()
  return s.startsWith('- ') || /^\d+\.[ \t]/.test(s)
}

/** Indsæt blank linje før første bullet i en liste der følger prosa. */
function blankBeforeLists(text: string): string {
  const out: string[] = []
  for (const line of text.split('\n')) {
    if (isBulletLine(line) && out.length) {
      const prev = out[out.length - 1] as string
      if (prev.trim() && !isBulletLine(prev)) out.push('')
    }
    out.push(line)
  }
  return out.join('\n')
}

/** ` - ` inline bullets → liste (kun ægte liste: 2+ markører). */
function inlineBulletsToList(text: string): string {
  if ((text.match(INLINE_BULLET) || []).length < 2) return text
  return blankBeforeLists(text.replace(INLINE_BULLET, '\n- '))
}

/** En tabel-celle der KUN er bindestreger/koloner/whitespace = separator-celle. */
const SEP_CELL = /^\s*:?-{1,}:?\s*$/

/** Split en `|`-region i celler; drop ydre tomme (før første/efter sidste pipe). */
function splitCells(region: string): string[] {
  const parts = region.split('|')
  if (parts.length && (parts[0] as string).trim() === '') parts.shift()
  if (parts.length && (parts[parts.length - 1] as string).trim() === '') parts.pop()
  return parts
}

/** Hel tabel mast sammen på én linje → rigtige rækker. null hvis ikke crammed. */
function reflowLineTable(line: string): string | null {
  const first = line.indexOf('|')
  const last = line.lastIndexOf('|')
  if (first < 0 || last <= first) return null
  const prefix = line.slice(0, first)
  const region = line.slice(first, last + 1)
  const suffix = line.slice(last + 1)
  const cells = splitCells(region)
  if (cells.length < 4) return null
  // Find første run af >=2 sammenhængende separator-celler = kolonne-antal.
  let sepStart = -1
  let sepLen = 0
  let i = 0
  while (i < cells.length) {
    if (SEP_CELL.test(cells[i] as string)) {
      let j = i
      while (j < cells.length && SEP_CELL.test(cells[j] as string)) j++
      if (j - i >= 2) { sepStart = i; sepLen = j - i; break }
      i = j
    } else i++
  }
  if (sepStart < 1) return null // header skal være FØR separator på samme linje
  const n = sepLen
  let header = cells.slice(0, sepStart).map((c) => c.trim())
  let data = cells.slice(sepStart + sepLen).map((c) => c.trim())
  // Hele rækker uden linjeskift — `| a | b | | c | d |` — giver en tom celle
  // mellem rækkerne. Spejl af `markdown_structure.py` (19/9-2026); kun når
  // mønstret holder hele vejen.
  if (header.length === n + 1 && header[n] === '') {
    header = header.slice(0, n)
    if (data[0] === '') data = data.slice(1)
    let alle = true
    for (let k = n; k < data.length; k += n + 1) if (data[k] !== '') { alle = false; break }
    if (alle) data = data.filter((_, k) => k % (n + 1) !== n)
  }
  const rows = [`| ${header.join(' | ')} |`, `| ${Array(n).fill('---').join(' | ')} |`]
  for (let k = 0; k < data.length; k += n) rows.push(`| ${data.slice(k, k + n).join(' | ')} |`)
  const out: string[] = []
  if (prefix.trim()) out.push(prefix.replace(/\s+$/, ''))
  out.push('', rows.join('\n'), '')
  if (suffix.trim()) out.push(suffix.replace(/^\s+/, ''))
  return out.join('\n')
}

/** Genskab tabeller hvis hele rækken er mast sammen på én linje. */
function reflowCrammedTables(text: string): string {
  if (!text.includes('|')) return text
  return text
    .split('\n')
    .map((line) => ((line.match(/\|/g) || []).length >= 4 ? reflowLineTable(line) ?? line : line))
    .join('\n')
}

/** Sæt JSON'en ned på sin egen linje når den står på fence-markørens linje.
 *
 *  MÅLT 25/10-2026 (side-2430432a89): 58 af 59 `wrong-lang`-poster i
 *  `state/flade_log.jsonl` havde formen ` ```jarvis-ui {"type":… ` — JSON'en
 *  stod på markørens linje. I CommonMark bliver hele resten af linjen en del af
 *  info-stringen, så `lang` bliver `jarvis-ui` men `code` bliver TOM, og
 *  `parseNativeRichSpec('')` returnerer null. Fladen falder tilbage til en tom
 *  kodeblok.
 *
 *  Målt i rendereren: mast form → 0 `.native-rich`, 1 `.chat-codeblock`.
 *  Korrekt form → 1 `.native-rich`, 0 `.chat-codeblock`.
 *
 *  Serveren normaliserer det samme (`jarvis_ui_guard.normalisér`) og sender
 *  `scan_correction`. Men den korrektion ankommer EFTER deltaerne er streamet,
 *  så klienten rendrer den maste form i mellemtiden — og hvis korrektionen
 *  falder bort (fail-open, afbrudt strøm, genindlæst historik) står fejlen
 *  permanent. Derfor rettes formen også HER: det er den eneste vej der virker
 *  uanset om korrektionen når frem.
 *
 *  Reparationen er smal og deterministisk: kun når der står noget efter
 *  ` ```jarvis-ui ` på SAMME linje, og det starter med `{`. Alt andet lades urørt
 *  — en form der allerede er korrekt må ikke kunne ændres af dette.
 */
function unfoldJarvisUiFence(text: string): string {
  if (!text.includes('jarvis-ui')) return text
  const protectedFences = scanFences(text)
  let protectedIndex = 0
  // Lukke-fencen SKAL sluges med i samme greb når den står på næste linje.
  // Målt 25/10-2026: uden det blev der to lukke-fences, og alt prosaen efter
  // blokken blev spist ind i en kodeblok — en reparation der ødelagde mere end
  // den rettede. `(?:\n[ \t]*(`{3,}|~{3,})[ \t]*)?` tager den KUN hvis den står
  // umiddelbart efter, og den skrives tilbage som én.
  // To former, målt i `state/flade_log.jsonl` 25/10-2026:
  //
  //   A. ` ```jarvis-ui {json} `            — JSON på markørens linje, ingen lukke-fence
  //   B. ` ```jarvis-ui {json} ``` `        — samme, men lukke-fencen står på SAMME linje
  //
  // Form B fandtes i de poster min første udgave ikke rettede: regex'en krævede
  // at JSON'en sluttede linjen, så `}]} ``` ` faldt uden for. Den fanges nu ved
  // at tillade en valgfri lukke-fence som hale på samme linje.
  return text.replace(
    /^([ \t]{0,3})(`{3,}|~{3,})jarvis-ui[ \t]+(\{.*?\})[ \t]*(`{3,}|~{3,})?[ \t]*(?:\n[ \t]*(`{3,}|~{3,})[ \t]*)?$/gm,
    (match, indent: string, fence: string, json: string, hale: string | undefined, naeste: string | undefined, offset: number) => {
      while (protectedIndex < protectedFences.length && protectedFences[protectedIndex]!.end <= offset) protectedIndex++
      const current = protectedFences[protectedIndex]
      if (current && current.start < offset && offset < current.end) return match
      return `${indent}${fence}jarvis-ui\n${json}\n${indent}${hale ?? naeste ?? fence}`
    },
  )
}

/** Hovedfunktion: kør hele kæden over hver text-segment. */
export function enforceStructure(md: string): string {
  // Fence-formen rettes FØRST: `splitProtected` bruger `scanFences`, og en mast
  // fence er teknisk set en gyldig åbning — den ville blive beskyttet som en
  // fence og aldrig nå prosa-reglerne. Rækkefølgen er ikke kosmetisk.
  const segs = splitProtected(unfoldJarvisUiFence(md))
  return segs
    .map((s) => {
      if (s.kind === 'fence') return s.body
      let t = s.body
      const codeSpans: string[] = []
      t = t.replace(/(?<!`)(`{1,2})(?!`)[\s\S]*?\1(?!`)/g, (code) => {
        codeSpans.push(code)
        return `\0${codeSpans.length - 1}\0`
      })
      // Crammed tabeller FØRST → celler på egne linjer før resten af kæden.
      t = reflowCrammedTables(t)
      t = boldNumberToList(t)
      // Inline → blok FØRST, så de linje-baserede regler ser rigtige linjer.
      t = mapPlainLines(t, (line) => inlineBulletsToList(inlineAtxToBlock(inlineStatementToParagraph(line))))
      // Bevar modellens fed tekst og em dash som skrevet. Kun eksplicitte Markdown-markører repareres.
      return t.replace(/\n{3,}/g, '\n\n')
        .replace(/\0(\d+)\0/g, (_, index: string) => codeSpans[Number(index)] ?? '')
    })
    .join('')
}
