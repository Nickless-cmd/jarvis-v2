/**
 * MÅLING — working-step-overgangen som sidelæns glid (2/12-2026). Samler billeder (rAF) af den indglidende tekst og af den udglidende (::before) over et skift
 * og dømmer: den nye starter til højre og gennemsigtig og ender på plads; den gamle starter på plads og ender til venstre og gennemsigtig; DOM rummer kun det nyeste trin.
 *
 *   cd apps/jarvis-desk
 *   npx vite --port 5299 --strictPort &
 *   node src/harness/titel-glid.maal.mjs
 */
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const BASE = 'http://localhost:5299/src/harness/workingstep.maal.html'
const browser = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const page = await browser.newPage({ viewport: { width: 900, height: 900 } })
const fejl = []
const kontrol = (navn, ok, faktisk) => {
  console.log(`${ok ? 'OK  ' : 'FEJL'} ${navn}${ok ? '' : ` — ${JSON.stringify(faktisk)}`}`)
  if (!ok) fejl.push(navn)
}
await page.goto(BASE)
await page.waitForSelector('.rv-arbejdsrunde', { timeout: 15000 })

/** Optag `ms` millisekunder af begge lag, billede for billede. */
const optag = (ms) => page.evaluate((varighed) => new Promise((klar) => {
  const t0 = performance.now(), ud = []
  const ty = (t) => { const m = /matrix\(([^)]+)\)/.exec(t); return m ? Number(m[1].split(',')[4]) : 0 }
  const trin = () => {
    const w = document.querySelector('.rv-arbejdsfortaelling.rv-titelGlid')
    const ind = w?.querySelector('.rv-titelGlidInd')
    if (w && ind) {
      const a = getComputedStyle(ind), b = getComputedStyle(w, '::before')
      ud.push({ t: Math.round(performance.now() - t0), indO: Number(a.opacity), indX: ty(a.transform), udO: b.content === 'none' || b.content === 'normal' ? null : Number(b.opacity), udX: ty(b.transform), forrige: w.getAttribute('data-forrige'), tekst: w.textContent })
    }
    if (performance.now() - t0 < varighed) requestAnimationFrame(trin); else klar(ud)
  }
  requestAnimationFrame(trin)
}), ms)

const sæt = (patch) => page.evaluate((p) => window.__sæt(p), patch)
await sæt({ workingStep: 'Læser kildefilerne' })
await page.waitForTimeout(600)
const optagelse = optag(700)
await sæt({ workingStep: 'Kører testsuiten' })
const f = await optagelse
const med = f.filter((x) => x.forrige)
const foerste = med[0], sidste = med[med.length - 1]
kontrol('1. skiftet bærer den gamle tekst som data-forrige', Boolean(foerste) && foerste.forrige === 'Læser kildefilerne', foerste)
kontrol('2. DOM rummer kun det nyeste trin (ingen dobbelt tekst)', med.every((x) => x.tekst === 'Kører testsuiten'), med.slice(0, 3))
kontrol('3. den nye tekst starter til højre og næsten gennemsigtig', foerste && foerste.indX > 5 && foerste.indO < 0.5, foerste)
kontrol('4. den nye tekst ender på plads og fuldt synlig', sidste && Math.abs(sidste.indX) < 0.5 && sidste.indO > 0.98, sidste)
kontrol('5. den gamle tekst starter på plads og synlig', foerste && foerste.udO !== null && foerste.udO > 0.5 && Math.abs(foerste.udX) < 6, foerste)
kontrol('6. den gamle tekst ender til venstre og gennemsigtig', sidste && sidste.udO !== null && sidste.udO < 0.05 && sidste.udX < -5, sidste)
const mellem = med.filter((x) => x.indO > 0.2 && x.indO < 0.8)
kontrol('7. overgangen er glidende (flere billeder undervejs, ikke et blink)', mellem.length >= 4, { billeder: mellem.length, alle: med.length })
const varighed = (med[med.length - 1]?.t ?? 0) - (med[0]?.t ?? 0)
kontrol('8. glidet bliver ved med at være målt i ca. 340 ms', varighed >= 300, varighed)
/** Antal pixels i titlen der afviger tydeligt fra baggrunden — 0 betyder usynlig tekst (shimmerens `background-clip: text` udelader børn med egen animation). */
const pixels = async () => {
  const png = PNG.sync.read(await (await page.$('.rv-arbejdsfortaelling')).screenshot())
  const bg = [png.data[0], png.data[1], png.data[2]]
  let n = 0
  for (let i = 0; i < png.data.length; i += 4) if (Math.abs(png.data[i] - bg[0]) + Math.abs(png.data[i + 1] - bg[1]) + Math.abs(png.data[i + 2] - bg[2]) > 120) n++
  return n
}
await sæt({ workingStep: 'Læser kildefilerne' })
await page.waitForTimeout(800)
const stabil = await pixels()
await sæt({ workingStep: 'Kører testsuiten' })
const under = []
for (const ms of [120, 120, 120, 500]) { await page.waitForTimeout(ms); under.push(await pixels()) }
kontrol('9. titlen er SYNLIG under den aktive linjes shimmer (stabil)', stabil > 100, { pixels: stabil })
kontrol('10. titlen er synlig mens og efter den glider (shimmer-sweepet kan give korte huller)', under.filter((n) => n > 100).length >= 3 && under[under.length - 1] > 100, { under })
// ── Lysbåndet må KUN stå på glyffer (en blok betyder at klippet fejler — 0.6.486) ──
const boks = () => page.evaluate(() => { const r = document.querySelector('.rv-arbejdsrunde[data-aktiv-runde] .rv-titelGlidInd')?.getBoundingClientRect(); return r ? { x: r.x, y: r.y, width: r.width, height: r.height } : null })
const billede = async () => { const bb = await boks(); return PNG.sync.read(await page.screenshot({ clip: { x: bb.x, y: bb.y - 2, width: bb.width, height: bb.height + 4 } })) }
await sæt({ workingStep: 'Læser kildefilerne og kører testsuiten' }); await page.waitForTimeout(800)
await page.addStyleTag({ content: '.shimmer-v { display: none !important; }' }).then(async (h) => {
  await page.waitForTimeout(150)
  globalThis.__basis = await billede(); await h.evaluate((e) => e.remove())
})
const basis = globalThis.__basis
const erTekst = (png, x, y) => { for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x + dx, Y = y + dy; if (X < 0 || Y < 0 || X >= basis.width || Y >= basis.height) continue; const k = (Y * basis.width + X) * 4; if (basis.data[k] > 60) return true } return false }
let udenforGlyffer = 0, lyse = 0, billeder = 0, andelMax = 0
for (let i = 0; i < 40; i++) {
  await page.waitForTimeout(90)
  const png = await billede(); if (png.width !== basis.width || png.height !== basis.height) continue
  billeder++; let n = 0
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) { const k = (y * png.width + x) * 4; if (png.data[k] > 200 && png.data[k + 1] > 215) { n++; lyse++; if (!erTekst(png, x, y)) udenforGlyffer++ } }
  andelMax = Math.max(andelMax, n / (png.width * png.height))
}
kontrol('11. lysbåndet findes (der er lyse pixels under sweepet)', lyse > 30, { lyse, billeder })
kontrol('12. ALLE lyse pixels ligger på glyffer (ingen blok): 0 uden for tekstmasken', udenforGlyffer === 0, { udenforGlyffer, lyse, andelMax: +andelMax.toFixed(3) })
kontrol('13. højst en tekstflades andel er lys (en blok ville give > 0,4)', andelMax < 0.2, { andelMax: +andelMax.toFixed(3) })
await browser.close()
console.log(fejl.length ? `\n${fejl.length} FEJL` : '\nalle kontroller bestået')
process.exit(fejl.length ? 1 : 0)
