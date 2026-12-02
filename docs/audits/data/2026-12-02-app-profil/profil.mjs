import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { writeFileSync } from 'node:fs'
const SEK = Number(process.argv[2] ?? 45), VENT = Number(process.argv[3] ?? 1200)
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
if (!page) { console.log('ingen hovedside'); process.exit(1) }
// armeret: vent på en aktiv tur i denne instans (en aktiv rundelinje, en kørende række, eller tekst der streames)
const t0 = Date.now()
while (Date.now() - t0 < VENT * 1000) {
  const aktiv = await page.evaluate(() => Boolean(document.querySelector('.rv-arbejdsrunde[data-aktiv-runde], [data-koerer], .streaming-word-tail'))).catch(() => false)
  if (aktiv) break
  await page.waitForTimeout(500)
}
const aktivNu = await page.evaluate(() => Boolean(document.querySelector('.rv-arbejdsrunde[data-aktiv-runde], [data-koerer], .streaming-word-tail'))).catch(() => false)
if (!aktivNu) { console.log('ingen tur set inden for ventetiden'); process.exit(2) }
console.log('tur set — starter profilering', new Date().toISOString())
const cdp = await page.context().newCDPSession(page)
await cdp.send('Performance.enable'); await cdp.send('Profiler.enable'); await cdp.send('Profiler.setSamplingInterval', { interval: 500 })
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
const metr = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
const m0 = await metr()
await cdp.send('Profiler.start')
await cdp.send('Tracing.start', { categories: 'devtools.timeline,disabled-by-default-devtools.timeline,v8.execute,blink.user_timing', transferMode: 'ReportEvents' })
const tur = []
const start = Date.now()
while (Date.now() - start < SEK * 1000) {
  tur.push(await page.evaluate(() => ({ runder: document.querySelectorAll('.rv-arbejdsrunde').length, aktiv: document.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]').length, ord: document.querySelectorAll('jarvis-stream-word, .streaming-word').length, noder: document.querySelectorAll('*').length })).catch(() => null))
  await page.waitForTimeout(2000)
}
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r))
const { profile } = await cdp.send('Profiler.stop')
await cdp.send('Tracing.end'); await klar
const m1 = await metr()
writeFileSync('/tmp/claude-1000/prof/rå.json', JSON.stringify({ metrics: { m0, m1 }, tur, profile, ev }))
console.log('gemt', ev.length, 'hændelser,', profile.nodes.length, 'profilnoder')
await b.close()
