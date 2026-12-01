/**
 * Verificerer fart-lab'en som VÆRKTØJ: én strøm ad gangen i samtalebredde, at hastigheden faktisk ændrer visningstiden,
 * at samme tekst vises ved alle hastigheder, at blind hastighed skjuler og afslører, og at vurderinger gemmes.
 * Exit 1 hvis et tjek fejler. Den bedømmer ikke hvilken hastighed der er bedst.
 *
 *   npx vite --port 5391 --strictPort &
 *   CH=<valgfri chromium> node src/harness/pacer-isolation/fart-lab.verify.mjs [skærmbillede-mappe]
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const URL = process.env.LAB_URL ?? 'http://localhost:5391/src/harness/pacer-isolation/fart-lab.html'
const ud = process.argv[2]
if (ud) mkdirSync(ud, { recursive: true })
const SC = 'Afsluttende besvarelse, jævn (ca. 1400 tegn)'
const resultater = []
const tjek = (navn, ok, d = '') => { resultater.push(ok); console.log(`${ok ? 'OK  ' : 'FEJL'} ${navn}${d ? '  — ' + d : ''}`) }

const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 1500, height: 800 } })
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e).slice(0, 200)))
p.on('console', (m) => { if (m.type() === 'error') fejl.push('console: ' + m.text().slice(0, 160)) })
await p.goto(URL, { waitUntil: 'networkidle' })
await p.selectOption('select[aria-label="Scenarie"]', { label: SC })

const tekst = () => p.evaluate(() => (document.querySelector('[data-scroll]')?.textContent ?? '').replace(/\s+/g, ' ').trim())
/** Afspil og mål tiden (ms) til teksten holder op med at vokse i 2 s efter alt er leveret. */
async function koer(variantLabel, hastLabel, regLabel) {
  await p.check(`label:has-text("${variantLabel}") input`)
  if (hastLabel) await p.check(`label:has-text("${hastLabel}") input`)
  await p.check(`label:has-text("${regLabel}") input`)
  const t0 = Date.now()
  await p.click('button:has-text("Afspil"), button:has-text("Gentag")')
  let sidstLaengde = -1, stabilSiden = 0
  for (;;) {
    await p.waitForTimeout(250)
    const t = await tekst()
    if (t.length === sidstLaengde && Date.now() - t0 > 6000) { if (Date.now() - stabilSiden > 1500) return { ms: stabilSiden - t0, tekst: t } } else { sidstLaengde = t.length; stabilSiden = Date.now() }
    if (Date.now() - t0 > 40000) return { ms: -1, tekst: t }
  }
}

const r100 = await koer('D (SP10+R2+G06)', '100 %', 'uændret')
tjek('præcis én tekststrøm vises', (await p.$$('[data-strom]')).length === 1)
const bredde = await p.$eval('[data-strom]', (e) => e.getBoundingClientRect().width)
tjek('strømmen er i samtalebredde (≤ 820 px)', bredde <= 821, `${Math.round(bredde)} px`)
if (ud) await p.screenshot({ path: `${ud}/fart-d-100.png` })
const r65 = await koer('D (SP10+R2+G06)', '65 %', 'uændret')
tjek('D: 65 % tager længere tid end 100 %', r65.ms > r100.ms + 800, `${r100.ms} → ${r65.ms} ms`)
tjek('D: samme tekst ved 100 % og 65 %', r100.tekst === r65.tekst && r100.tekst.length > 800, `${r100.tekst.length} tegn`)
const r65a = await koer('D (SP10+R2+G06)', '65 %', 'afdæmpet')
tjek('D: afdæmpet regulering er langsommere end uændret ved 65 %', r65a.ms >= r65.ms, `uændret ${r65.ms} · afdæmpet ${r65a.ms} ms`)
const d100b = await koer('D (SP10+R2+G06)', '100 %', 'uændret')
tjek('en gentagelse med samme indstilling giver samme visningstid (±0,7 s)', Math.abs(d100b.ms - r100.ms) < 700, `${r100.ms} / ${d100b.ms} ms`)
const e100 = await koer('E (Soft, original)', '100 %', 'uændret')
const e65 = await koer('E (Soft, original)', '65 %', 'uændret')
tjek('E: 65 % tager længere tid end 100 % (efter en kørsel i samme side)', e65.ms > e100.ms + 2000, `${e100.ms} → ${e65.ms} ms`)
tjek('E og D viser samme tekst', e100.tekst === r100.tekst)
if (ud) await p.screenshot({ path: `${ud}/fart-e-65.png` })

// H (fastholdt tempo): ét tempo hele vejen
const h100 = await koer('H (fastholdt tempo)', '100 %', 'uændret')
const h65 = await koer('H (fastholdt tempo)', '65 %', 'uændret')
tjek('H: 65 % tager længere tid end 100 %', h65.ms > h100.ms + 2000, `${h100.ms} → ${h65.ms} ms`)
tjek('H: samme tekst som D', h65.tekst === r100.tekst)
// Konstans: vækst pr. sekund i midten af en H 65 %-kørsel skal være næsten ens (ingen sløv start, ingen bremse)
await p.click('button:has-text("Gentag"), button:has-text("Afspil")')
const v0 = []
for (let i = 0; i < 11; i++) { await p.waitForTimeout(1000); v0.push((await tekst()).length) }
const vaekst = v0.slice(1).map((x, i) => x - v0[i]).slice(0, 9) // sekund 2..10
const mid = vaekst.slice(0, 8)
const spredning = (Math.max(...mid) - Math.min(...mid)) / (mid.reduce((a, b) => a + b, 0) / mid.length)
tjek('H 65 %: tempoet er konstant gennem de første 9 sekunder (spredning ≤ 20 %)', spredning <= 0.2, `vækst pr. s: ${mid.join(' ')} · spredning ${(spredning * 100).toFixed(0)} %`)

// Blind hastighed
await p.check('text=Blind hastighed')
tjek('de tre hastighedsvalg er deaktiveret i blind-tilstand', (await p.$$eval('[data-valg] label:has-text("%") input[type=radio][disabled]', (n) => n.length)) === 3)
await p.click('button:has-text("Gentag"), button:has-text("Afspil")')
await p.waitForTimeout(1500)
tjek('den valgte hastighed er skjult før afsløring', (await p.$$('[data-afsloeret]')).length === 0)
await p.click('text=Afslør hastighed')
const afsl = await p.$eval('[data-afsloeret]', (e) => e.textContent)
tjek('afsløret hastighed er 100, 80 eller 65 %', ['100 %', '80 %', '65 %'].includes(afsl), afsl)

// Vurdering og målinger
await p.selectOption('select[aria-label="Naturlighed"]', '4')
tjek('vurdering gemmes og tælles', (await p.textContent('button:has-text("Kopiér vurderinger")')).includes('(1)'))
await p.check('text=Vis målinger')
tjek('målinger vises når de slås til', (await p.$$('[data-maal]')).length === 1)
if (ud) await p.screenshot({ path: `${ud}/fart-blind.png` })
tjek('ingen sidefejl', fejl.length === 0, fejl.slice(0, 2).join(' | '))
await b.close()
const faldt = resultater.filter((x) => !x).length
console.log(`\n${resultater.length - faldt}/${resultater.length} tjek bestået`)
process.exit(faldt ? 1 : 0)
