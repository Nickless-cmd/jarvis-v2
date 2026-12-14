/**
 * VERIFIKATION: er den sene runde fuld bredde — og kollapser den stadig?
 *
 * To krav der kan trække hver sin vej:
 *   1. Runden skal have forælderens bredde (342 px ved 390 px viewport), så en
 *      tekstblok i den ikke klemmes ned i en smal kolonne.
 *   2. Kollapset skal stadig fjerne HØJDEN (grid-template-rows 1fr → 0fr), som
 *      `width: 100%` ikke må forstyrre.
 *
 * Kør: npx vite --port 5199  ·  node src/harness/verificer-runde-bredde.mjs
 */
import { chromium } from 'playwright'

const URL = 'http://localhost:5199/src/harness/turhoved.html'
const SÆTNING = 'Der findes ikke en root-adgangskode til den drone der ligger og det er ikke noget jeg kan gætte mig til'

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 390, height: 1200 } })
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForSelector('.chat-flow', { timeout: 15000 })

const fejl = []

// --- 1. Bredde: en sen runde MED tekst skal fylde forælderen ---
await page.evaluate(() => window.__sætTilstand('live'))
await page.evaluate(() => window.__sætBlokke('ekstra-runde'))
await page.waitForTimeout(900)

const bredde = await page.evaluate((sætning) => {
  const tekstEl = document.querySelector('.chat-flow-runde .rv-sumT, .chat-flow-runde .rv-arbejdsfortaelling, .chat-flow-runde p')
  if (tekstEl) tekstEl.textContent = sætning
  const runde = document.querySelector('.chat-flow-runde')
  const forælder = document.querySelector('.chat-flow-answer--ordered')
  const rr = runde?.getBoundingClientRect()
  const fr = forælder?.getBoundingClientRect()
  return {
    rundeW: rr ? Math.round(rr.width) : null,
    forælderW: fr ? Math.round(fr.width) : null,
    tekstW: tekstEl ? Math.round(tekstEl.getBoundingClientRect().width) : null,
  }
}, SÆTNING)

console.log('=== bredde (ekstra-runde, lang tekst) ===')
console.log('  ' + JSON.stringify(bredde))
if (bredde.rundeW === null || bredde.forælderW === null) fejl.push('kunne ikke måle containere')
else if (bredde.rundeW < bredde.forælderW - 2) fejl.push(`runden er ${bredde.rundeW}px, forælderen ${bredde.forælderW}px — kollapset bredde`)

// --- 2. Kollaps: højden skal gå mod nul ---
await page.evaluate(() => window.__sætTilstand('terminal'))
await page.waitForTimeout(1200)
const kollaps = await page.evaluate(() => {
  const runde = document.querySelector('.chat-flow-runde')
  if (!runde) return { findes: false }
  const r = runde.getBoundingClientRect()
  const cs = getComputedStyle(runde)
  return {
    findes: true,
    h: Math.round(r.height * 10) / 10,
    levetid: runde.getAttribute('data-levetid'),
    rows: cs.gridTemplateRows,
  }
})
console.log('\n=== kollaps (terminal) ===')
console.log('  ' + JSON.stringify(kollaps))
if (kollaps.findes && kollaps.h > 2) fejl.push(`kollapset runde er stadig ${kollaps.h}px høj`)

await page.screenshot({ path: '/tmp/verificer-runde.png', fullPage: true })
await browser.close()

if (fejl.length) { console.log('\nFEJL:'); for (const f of fejl) console.log('  ✗ ' + f); process.exit(1) }
console.log('\n✓ runden er fuld bredde OG kollapser stadig')
