/**
 * Visuel måling: screenshots af de faktiske flader ved bred og smal viewport.
 * Bruges til før/efter-sammenligning. Kører mod vite dev-server på 5175.
 *
 *   node scripts/visual-shots.mjs <ud-mappe> [url]
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const ud = process.argv[2] || '/tmp/visual'
const url = process.argv[3] || 'http://127.0.0.1:5175/flade-visual.html'
mkdirSync(ud, { recursive: true })

const visninger = [
  { navn: 'bred', viewport: { width: 1100, height: 1000 } },
  { navn: 'smal', viewport: { width: 390, height: 900 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
]

const browser = await chromium.launch()
try {
  for (const v of visninger) {
    const ctx = await browser.newContext({ viewport: v.viewport, isMobile: v.isMobile, hasTouch: v.hasTouch, deviceScaleFactor: v.deviceScaleFactor ?? 1 })
    const page = await ctx.newPage()
    await page.goto(url, { waitUntil: 'networkidle' })
    // Vent til fladerne faktisk er i DOM'en — ellers måler vi en tom side.
    await page.waitForSelector('[data-flade="chart-bar"] svg', { timeout: 15000 })
    await page.waitForTimeout(400)
    await page.screenshot({ path: `${ud}/flade-${v.navn}.png`, fullPage: true })

    // Bevis at værktøjslinjen dukker op ved hover (kun mus-enheder).
    if (v.navn === 'bred') {
      const foer = await page.evaluate(() => {
        const el = document.querySelector('[data-flade="stats"] .flade-vaerktoejer')
        return el ? getComputedStyle(el).opacity : null
      })
      await page.hover('[data-flade="stats"]')
      await page.waitForTimeout(350)
      const efter = await page.evaluate(() => {
        const el = document.querySelector('[data-flade="stats"] .flade-vaerktoejer')
        return el ? getComputedStyle(el).opacity : null
      })
      console.log(`=== HOVER: opacity ${foer} -> ${efter} ===`)
      await page.screenshot({ path: `${ud}/flade-bred-hover.png`, fullPage: true })
    }

    // Mål geometrien: flugter søjler og kategorietiketter?
    const maal = await page.evaluate(() => {
      const svar = {}
      const chart = document.querySelector('[data-flade="chart-bar"] svg')
      if (chart) {
        const kasser = [...chart.querySelectorAll('rect')].map((r) => {
          const b = r.getBoundingClientRect()
          return { x: Math.round(b.x), w: Math.round(b.width), h: Math.round(b.height) }
        })
        const tekster = [...chart.querySelectorAll('text')].map((t) => {
          const b = t.getBoundingClientRect()
          return { tekst: t.textContent, cx: Math.round(b.x + b.width / 2) }
        })
        svar.chart = { kasser, tekster, bredde: Math.round(chart.getBoundingClientRect().width) }
      }
      const linje = document.querySelector('[data-flade="chart-line"] svg')
      if (linje) {
        svar.linje = {
          polylinjer: linje.querySelectorAll('polyline').length,
          punkter: linje.querySelectorAll('circle').length,
          kategorier: linje.querySelectorAll('text').length,
        }
      }
      const knap = document.querySelector('.flade-vaerktoej-knap')
      if (knap) {
        const cs = getComputedStyle(knap)
        svar.knap = { baggrund: cs.backgroundColor, kant: cs.borderColor, radius: cs.borderRadius, farve: cs.color }
      }
      svar.overflow = document.documentElement.scrollWidth > document.documentElement.clientWidth
      return svar
    })
    console.log(`=== ${v.navn} ===`)
    console.log(JSON.stringify(maal, null, 1))
    await ctx.close()
  }
} finally {
  await browser.close()
}
console.log(`screenshots: ${ud}/flade-bred.png ${ud}/flade-smal.png`)
