/**
 * MÅLING — venter hovedfoldet på PACEN, eller lukker det på ANKOMST?
 *
 * Bjørn 28/11-2026: «foldet skal ske før slutbeskeden eller samtidig.. pacen
 * burde være upåvirket af foldet.. foldet er jo bar en animation der skjuler
 * synteser og runder før foldet».
 *
 * Gaten i `ChatFlowPresentation` er
 *   aaben = aabenManuelt ?? ((streaming || (explicitProtocol && !svarFaerdigPacet)) && …)
 * hvor `svarFaerdigPacet` er pacerens cursor (`targetSvar === vistSvar`).
 *
 * RETTET 28/11-2026: første udgave læste `visibility`/`opacity` på
 * `.chat-flow-answer` og konkluderede «synlig gennem hele forløbet». Det var
 * forkert — besvarelsen holdes skjult via `data-fold-pending` (sat af
 * `skjulSvar = !foldNede`), ikke via CSS-synlighed. Målingen læser nu den
 * attribut, som er det signal koden faktisk sætter.
 *
 * Kør: node src/harness/maal-fold-pace.mjs
 */
import { chromium } from 'playwright'

const URL = 'http://localhost:5299/src/harness/fold-overgang.html?mode=code'

const browser = await chromium.launch()
const page = await browser.newPage()
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForSelector('.chat-flow-gruppe-ydre')

const sample = () => page.evaluate(() => {
  const ydre = document.querySelector('.chat-flow-gruppe-ydre')
  const gruppe = document.querySelector('.chat-flow-gruppe')
  const svar = document.querySelector('.chat-flow-answer')
  const tekst = (svar?.textContent ?? '').trim()
  return {
    findes: !!ydre,
    aaben: ydre?.getAttribute('data-aaben') ?? null,
    pending: ydre?.hasAttribute('data-fold-pending') ?? null,
    svarPending: svar?.hasAttribute('data-fold-pending') ?? null,
    rows: gruppe ? getComputedStyle(gruppe).gridTemplateRows : null,
    svarLen: tekst.length,
  }
})

const linje = (t, s) => `t=${String(t).padStart(4)} findes=${s.findes ? 'J' : 'N'} aaben=${String(s.aaben).padEnd(5)} pending=${s.pending ? 'J' : 'N'} svarPending=${s.svarPending ? 'J' : 'N'} rows=${String(s.rows).padEnd(9)} svar=${String(s.svarLen).padStart(3)}`

const spor = []
const optag = async (fase, ms) => {
  const t0 = Date.now()
  while (Date.now() - t0 < ms) {
    spor.push({ fase, t: Date.now() - t0, ...(await sample()) })
    await page.waitForTimeout(25)
  }
}

console.log('=== FASE 1: arbejde (streaming, intet svar) ===')
await optag('arbejde', 200)
for (const s of spor) console.log(linje(s.t, s))

console.log('\n=== FASE 2: svaret begynder, transporten kører STADIG ===')
spor.length = 0
await page.evaluate(() => window.__fase('svar'))
await optag('svar', 1400)
for (const s of spor) console.log(linje(s.t, s))
const fase2 = [...spor]

console.log('\n=== FASE 3: transporten slutter ===')
spor.length = 0
await page.evaluate(() => window.__fase('slut'))
await optag('slut', 1200)
for (const s of spor) console.log(linje(s.t, s))
const fase3 = [...spor]

// ── dommen ────────────────────────────────────────────────────────────────
console.log('\n=== DOMME ===')
const foersteLukket = fase2.find((s) => s.aaben === 'false')
if (!foersteLukket) {
  console.log('FEJL — folden lukkede ALDRIG mens transporten kørte: gaten holder den åben (pace-afhængig)')
} else {
  console.log(`folden lukkede ved t=${foersteLukket.t} ms, svar=${foersteLukket.svarLen} tegn`)
}

// Foldet må ikke vente på at paceren indhenter: ved lukning skal svaret være
// KORTERE end sin fulde længde, ellers er der intet at vente på.
const fuld = Math.max(...fase3.map((s) => s.svarLen))
if (foersteLukket) {
  console.log(foersteLukket.svarLen < fuld
    ? `OK — folden lukkede FØR svaret var færdigpacet (${foersteLukket.svarLen} af ${fuld} tegn): uafhængig af pacen`
    : `MISTÆNKELIGT — folden lukkede først da svaret var fuldt (${fuld} tegn)`)
}

// Besvarelsen må ikke være afsløret mens folden stadig animerer.
const afsloeret = fase2.find((s) => s.aaben === 'true' && s.svarPending === false && s.svarLen > 0)
console.log(afsloeret
  ? `FEJL — besvarelsen var afsløret mens folden var åben (t=${afsloeret.t}, ${afsloeret.svarLen} tegn)`
  : 'OK — besvarelsen var ikke afsløret mens folden var åben')

const slut = fase3.at(-1)
console.log(`slut: findes=${slut.findes} aaben=${slut.aaben} pending=${slut.pending} svar=${slut.svarLen}`)

await browser.close()
