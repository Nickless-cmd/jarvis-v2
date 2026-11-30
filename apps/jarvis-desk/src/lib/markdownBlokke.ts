/**
 * Del markdown i blokke der kan parses HVER FOR SIG — til streaming.
 *
 * Målt 19/9-2026 (Jarvis' fund, vores måling): MarkdownRenderer parsede HELE
 * den akkumulerede tekst ved hver delta. Et svar på 13.500 tegn i 24-tegns
 * stykker: 566 renders, tiden pr. render voksede fra 2,9 til 27,5 ms —
 * kvadratisk, og nok til at mætte render-tråden mod slutningen af et langt
 * svar. Det var den hakkende streaming.
 *
 * Med blokke er en færdig blok en uforanderlig streng; den memoiseres og
 * parses aldrig igen. Kun den sidste — den der stadig skrives — parses.
 *
 * Et skel lægges kun ved en tom linje UDEN FOR en kodeblok, og kun hvor den
 * næste blok ikke hører til den forrige:
 *  - næste linje starter med mellemrum/tab (fortsættelse i et listepunkt
 *    eller en indrykket kodeblok),
 *  - næste linje er et listepunkt og den forrige blok var en liste («løs»
 *    liste med tomme linjer mellem punkterne — ellers blev det to lister).
 * Tabeller har aldrig tomme linjer inden i sig og deles derfor aldrig.
 */
import { closingFence, openingFence, type FenceMark } from './fenceScanner'

const LISTEPUNKT = /^(?:\s{0,3}(?:[-*+]|\d{1,9}[.)])\s|\s{0,3}\*\*\d{1,3}\s*·\s)/
/** `[label]: url` — dokument-global, genererer ingen output selv. */
const REFERENCE_DEFINITION = /^ {0,3}\[[^\]^][^\]]*\]:/
/** `[^label]: tekst` — genererer en `<section class="footnotes">` ved dokumentets slutning. */
const FODNOTE_DEFINITION = /^ {0,3}\[\^[^\]]*\]:/

export function delIBlokke(md: string): string[] {
  const linjer = md.split('\n')
  const blokke: string[] = []
  let aktuel: string[] = []
  let fence: FenceMark | null = null

  for (let i = 0; i < linjer.length; i++) {
    const l = linjer[i]!
    // 29/9-2026: samme længde- og tegnregler som rendererens fence-scanner;
    // ellers kunne en kort ``` i en ````-blok splitte koden i to blokke.
    if (fence) {
      if (closingFence(l, fence)) fence = null
    } else {
      fence = openingFence(l)
    }
    if (!fence && l.trim() === '' && aktuel.length > 0) {
      // 29/9-2026: slice kopierede hele resten af dokumentet ved hvert skel;
      // indeks-opslag bevarer samme næste linje uden at kopiere den lange hale.
      let j = i + 1
      while (j < linjer.length && linjer[j]!.trim() === '') j++
      const naeste = j < linjer.length ? linjer[j] : undefined
      const blokErListe = aktuel.some((x) => LISTEPUNKT.test(x))
      const fortsaetter = naeste !== undefined && (
        /^[ \t]/.test(naeste) || (blokErListe && LISTEPUNKT.test(naeste))
      )
      if (!fortsaetter && naeste !== undefined) {
        blokke.push(aktuel.join('\n') + '\n')
        aktuel = []
        continue
      }
    }
    aktuel.push(l)
  }
  if (aktuel.length > 0) blokke.push(aktuel.join('\n'))
  // 30/11-2026 (målt): `[tekst][ref]` blev rå tekst når `[ref]: url` stod i en
  // anden blok — definitioner er dokument-globale for remark. De genererer
  // ingen output, så de blokke der citerer dem får dem som præfiks i stedet
  // for at blokkene slås sammen (som ville remounte paragraffen).
  //
  // Fodnote-definitioner genererer derimod en `<section data-footnotes>`, og
  // den må kun eje ÉN blok — ellers får hver blok sin egen kopi af noterne.
  // Målt 30/11-2026: den tidligere vej (hele teksten som én blok) remountede
  // hver paragraf efter den første når definitionen ankom sent i streamen.
  // Derfor får en blok der citerer en fodnote definitionen som præfiks, mens
  // rendereren dropper sektionen i alle blokke undtaget den der citerer den.
  const definitioner = linjer.filter(
    (l) => REFERENCE_DEFINITION.test(l) || FODNOTE_DEFINITION.test(l),
  )
  if (definitioner.length === 0) return blokke
  // Tom linje efter præfikset: en fodnote-definition er en container og ville
  // ellers sluge blokkens første linje som fortsat notetekst — så forsvandt
  // referencen fra brødteksten (målt 30/11-2026).
  const præfiks = definitioner.join('\n') + '\n\n'
  // Målt 30/11-2026: et præfiks tilføjer et node FORAN blokkens indhold, og
  // det remounter blokkens paragraf — også når teksten ellers er uændret.
  // Derfor får kun de blokke der faktisk citerer en definition præfikset.
  // Resten beholder deres tekst uændret og dermed deres DOM-identitet, også
  // når definitionen ankommer sent i streamen.
  // En blok der KUN består af definitioner genererer intet synligt output, men
  // den ville tælle som en ny blok og gøre den forrige blok «færdig» midt i
  // streamen. Den fjernes derfor, så blokantallet er det samme før og efter
  // definitionen ankommer.
  const kunDefinitioner = (b: string) =>
    b.split('\n').every((l) => l.trim() === '' || REFERENCE_DEFINITION.test(l) || FODNOTE_DEFINITION.test(l))
  const indhold = blokke.filter((b) => !kunDefinitioner(b))
  if (indhold.length === 0) return blokke
  const labels = definitioner
    .map((l) => /^ {0,3}\[([^\]]+)\]/.exec(l)?.[1] ?? '')
    .filter(Boolean)
  const citerer = (b: string) => {
    const uden = b
      .split('\n')
      .filter((l) => !REFERENCE_DEFINITION.test(l) && !FODNOTE_DEFINITION.test(l))
      .join('\n')
    return labels.some((lab) => uden.includes(`[${lab}]`))
  }
  return indhold.map((b) => (citerer(b) ? præfiks + b : b))
}

/** Sandt hvis blokken citerer en fodnote. Kun én blok må vise noterne, og det
 *  skal være en blok der både har definitionen (via præfikset) og referencen —
 *  ellers genererer remark ingen sektion. Målt 30/11-2026. */
export function blokEjerNoter(blok: string): boolean {
  const udenDefinitioner = blok
    .split('\n')
    .filter((l) => !FODNOTE_DEFINITION.test(l))
    .join('\n')
  return /\[\^[^\]]+\]/.test(udenDefinitioner)
}
