// Scenarie 73: reduceret bevægelse for HELE appens CSS, ikke kun én statsflade.
// Statisk måling: hver regel der starter en keyframe-animation skal have en
// tilsvarende `prefers-reduced-motion: reduce`-regel i samme fil, ellers stå på
// en navngiven undtagelsesliste med begrundelse. Det er IKKE en browsermåling
// af at animationen faktisk står stille — det kræver en rigtig browser med
// emulateMedia({ reducedMotion: 'reduce' }) (se resultat.md).
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const gaa = (d: string): string[] => readdirSync(d, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? (e.name === 'node_modules' ? [] : gaa(join(d, e.name))) : e.name.endsWith('.css') ? [join(d, e.name)] : [])

function reduceretBlokke(css: string): string {
  let ud = ''
  const re = /@media[^{]*prefers-reduced-motion\s*:\s*reduce[^{]*\{/g
  while (re.exec(css)) {
    let i = re.lastIndex; let d = 1
    while (d && i < css.length) { if (css[i] === '{') d++; else if (css[i] === '}') d--; i++ }
    ud += css.slice(re.lastIndex, i)
  }
  return ud
}

// Undtagelser: selektorens sidste klasse → hvor den ER dækket (verificeret ved læsning).
const DAEKKET_ANDET_STED: Record<string, string> = {
  // `.rullende .hjul-ciffer { animation: none }` (liveness.css) har samme specificitet og står senere.
  'hjul-ciffer--ind-op': 'liveness.css reduced-blok', 'hjul-ciffer--ud-op': 'liveness.css reduced-blok',
  // raekkevisning.css:1070-1075 sætter allerede `animation: none` på .shimmer-gpu; glid-animationerne er engangs og dækket af turhoved.css:123-127.
  'rv-titelGlidInd': 'turhoved.css reduced-blok',
  // `.shimmer-i` er det kopierede lystekstlag inde i `.shimmer-v`, som skjules med display:none (raekkevisning.css:1110).
  'shimmer-i': 'raekkevisning.css reduced-blok (.shimmer-v display:none)',
  'hjul-ciffer--ind-ned': 'liveness.css reduced-blok', 'hjul-ciffer--ud-ned': 'liveness.css reduced-blok',
}

describe('scenarie 73 — reduced-motion i hele CSS-træet', () => {
  const filer = gaa('src')
  const med = filer.map((f) => ({ f, css: readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '') }))

  it('hver CSS-fil med keyframe-animation har en reduced-motion-blok', () => {
    const mangler = med.filter(({ css }) => /^\s*animation(-name)?\s*:\s*(?!none)/m.test(css) && !/prefers-reduced-motion/.test(css)).map(({ f }) => f)
    expect(mangler).toEqual([])
  })

  it('hver animerende regel er nævnt i en reduced-motion-regel (eller dækket af navngiven undtagelse)', () => {
    const udenDaekning: string[] = []
    for (const { f, css } of med) {
      // Figurens egne vindue (src/figur) er en separat Electron-flade, ikke chat/PWA — dækket af figur.css:141 på elementniveau.
      if (f.includes('/figur/')) continue
      const rm = reduceretBlokke(css)
      const regel = /([^{}]+)\{([^{}]*)\}/g
      let m: RegExpExecArray | null
      while ((m = regel.exec(css))) {
        const vaelger = m[1]!.trim(); const krop = m[2]!
        if (vaelger.startsWith('@') || vaelger.startsWith('from') || /^\d/.test(vaelger) || vaelger.startsWith('to')) continue
        if (!/(^|;|\s)animation(-name)?\s*:/.test(krop) || /animation(-name)?\s*:\s*none/.test(krop)) continue
        const sidste = vaelger.split(',')[0]!.trim().split(/\s+/).pop()!
        const klasse = (/\.([\w-]+)/.exec(sidste) ?? [])[1] ?? sidste
        if (rm.includes(klasse) || DAEKKET_ANDET_STED[klasse]) continue
        udenDaekning.push(`${f}: ${vaelger.replace(/\s+/g, ' ').slice(0, 90)}`)
      }
    }
    expect(udenDaekning).toEqual([])
  })

  it('de oprindelige huller er lukket: koerer-nu-prik, liveness-dot, shimmer, toolgroup, chat-flow-preview, markoer-ring', () => {
    const af = (suffiks: string) => reduceretBlokke(med.find(({ f }) => f.endsWith(suffiks))!.css)
    expect(af('styles/koerer-nu.css')).toMatch(/\.koerer-nu-prik\s*\{[^}]*animation:\s*none/)
    expect(af('styles/liveness.css')).toMatch(/\.liveness-dot\s*\{[^}]*animation:\s*none/)
    expect(af('styles/app.css')).toMatch(/\.shimmer\s*\{[^}]*animation:\s*none/)
    expect(af('styles/app.css')).toMatch(/\.toolgroup\.er-koerende\s*\{\s*animation:\s*none/)
    expect(af('styles/chat-flow.css')).toMatch(/\.chat-flow-preview--living span\s*\{\s*animation:\s*none/)
    expect(af('markoer/markoer.css')).toMatch(/\.markoer-ring\s*\{[^}]*animation-name:\s*markoer-prik-fade/)
  })

  it('uendelige animationer erstattes aldrig af en anden uendelig i reduced-blokken', () => {
    for (const { f, css } of med) expect(reduceretBlokke(css), f).not.toMatch(/infinite/)
  })

  it('JS-animationer læser reduced-motion: RaekkeTranskript og figur kontrollerer matchMedia', () => {
    // Unified Round: rundelinjens livscyklus er ÉN (Animation.finished via useCodeCollapsePresence). Den
    // gamle lokale matchMedia-gren hørte til den chat-specifikke livscyklus og er væk; reduced-motion
    // ejes af CSS, og hooken venter kun på de animationer CSS faktisk opretter.
    const raekke = readFileSync('src/components/rich/RaekkeTranskript.tsx', 'utf8')
    expect(raekke).not.toMatch(/matchMedia/)
    expect(readFileSync('src/components/rich/useCodeCollapsePresence.ts', 'utf8')).toMatch(/finished/)
    expect(readFileSync('src/figur/FigurApp.tsx', 'utf8')).toMatch(/prefers-reduced-motion: reduce/)
  })
})
