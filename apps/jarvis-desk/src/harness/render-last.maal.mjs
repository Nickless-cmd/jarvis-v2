/**
 * MÅLING — klientens renderingsomkostning (2/12-2026, Bjørn: «den virker tung at loade … har før været årsag til den evige jagt på timingproblemer»).
 * Samler Chromium-spor (Paint, Layout, Style, Raster, Script) og Performance-metrikker over et vindue med en aktiv rundelinje, og sammenligner betingelser:
 * som bygget, uden shimmer, uden nogen animationer, og med working-step-skift. Headless bruger softwareraster, så tallene er RELATIVE (CPU-tid pr. betingelse), ikke GPU-procent.
 *   node src/harness/render-last.maal.mjs [sekunder=6]
 */
import { chromium } from 'playwright'
const SEK = Number(process.argv[2] ?? 6)
const browser = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const BETINGELSER = [
  ['som bygget (shimmer + glid)', '', false],
  ['uden shimmer', '.shimmer, .shimmer * { animation: none !important; }', false],
  ['uden nogen animationer', '*, *::before, *::after { animation: none !important; transition: none !important; }', false],
  ['som bygget + et working-step-skift hvert 900 ms', '', true],
]
console.log('| betingelse | hovedtråd (ms/s) | paint (ms/s) | layout+stil (ms/s) | raster (ms/s) | script (ms/s) | paint-hændelser/s | layouts/s |')
console.log('|---|---|---|---|---|---|---|---|')
for (const [navn, css, skift] of BETINGELSER) {
  const ctx = await browser.newContext({ viewport: { width: 412, height: 800 }, deviceScaleFactor: 2.6, isMobile: true })
  const page = await ctx.newPage()
  await page.goto('http://localhost:5299/src/harness/workingstep.maal.html')
  await page.waitForSelector('.rv-arbejdsrunde')
  if (css) await page.addStyleTag({ content: css })
  await page.evaluate(() => window.__sæt({ workingStep: 'Læser kildefilerne' }))
  await page.waitForTimeout(1500)
  const cdp = await ctx.newCDPSession(page)
  await cdp.send('Performance.enable')
  const haendelser = []
  cdp.on('Tracing.dataCollected', (d) => haendelser.push(...d.value))
  const m0 = Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
  await cdp.send('Tracing.start', { categories: 'devtools.timeline,disabled-by-default-devtools.timeline', transferMode: 'ReportEvents' })
  let timer
  if (skift) {
    const tekster = ['Læser kildefilerne', 'Kører testsuiten', 'Bygger projektet', 'Søger efter kaldere']
    let i = 0
    timer = setInterval(() => { page.evaluate((t) => window.__sæt({ workingStep: t }), tekster[++i % tekster.length]).catch(() => {}) }, 900)
  }
  await page.waitForTimeout(SEK * 1000)
  if (timer) clearInterval(timer)
  const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r))
  await cdp.send('Tracing.end'); await klar
  const m1 = Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
  const sum = (re) => haendelser.filter((e) => e.ph === 'X' && re.test(e.name)).reduce((a, e) => a + (e.dur ?? 0), 0) / 1000
  const antal = (re) => haendelser.filter((e) => e.ph === 'X' && re.test(e.name)).length
  const f = (x) => (x / SEK).toFixed(1)
  console.log(`| ${navn} | ${f((m1.TaskDuration - m0.TaskDuration) * 1000)} | ${f(sum(/^Paint$|^PrePaint$|^Layerize$|^UpdateLayer$/))} | ${f(sum(/^Layout$|^UpdateLayoutTree$|^RecalculateStyles$/))} | ${f(sum(/RasterTask|^Rasterize|^GPUTask$|ImageDecode/))} | ${f(sum(/^FunctionCall$|^EvaluateScript$|^RunTask$/ ) * 0)} | ${(antal(/^Paint$/) / SEK).toFixed(0)} | ${((m1.LayoutCount - m0.LayoutCount) / SEK).toFixed(0)} |`)
  await ctx.close()
}
await browser.close()

