import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { writeFileSync } from 'node:fs'
const SEK = Number(process.argv[2] ?? 40), VENT = Number(process.argv[3] ?? 1500)
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const aktiv = () => page.evaluate(() => Boolean(document.querySelector('.rv-arbejdsrunde[data-aktiv-runde], [data-koerer], .streaming-word-tail'))).catch(() => false)
console.log('armeret — afventer en tur', new Date().toISOString())
const t0 = Date.now(); while (Date.now() - t0 < VENT * 1000 && !(await aktiv())) await page.waitForTimeout(400)
if (!(await aktiv())) { console.log('ingen tur set'); process.exit(2) }
console.log('tur set — allokeringsprofil', SEK, 's')
const cdp = await page.context().newCDPSession(page)
await cdp.send('Performance.enable'); await cdp.send('HeapProfiler.enable')
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
const met = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
const m0 = await met()
await cdp.send('HeapProfiler.startSampling', { samplingInterval: 4096, includeObjectsCollectedByMajorGC: true, includeObjectsCollectedByMinorGC: true })
await cdp.send('Tracing.start', { categories: 'devtools.timeline,v8.gc', transferMode: 'ReportEvents' })
await page.waitForTimeout(SEK * 1000)
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r))
const { profile } = await cdp.send('HeapProfiler.stopSampling'); await cdp.send('Tracing.end'); await klar
const m1 = await met()
const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') tel.set(`${e.pid}:${e.tid}`, (tel.get(`${e.pid}:${e.tid}`) ?? 0) + 1)
const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]
const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const gc = E.filter((e) => /^MinorGC$|^MajorGC$|^V8.GC/.test(e.name))
const gcTyper = {}; for (const e of gc) gcTyper[e.name] = (gcTyper[e.name] ?? 0) + 1
const ud = { sek: SEK, gcAntal: gc.length, gcS: +(gc.reduce((a, e) => a + e.dur, 0) / 1e6).toFixed(2), gcTyper, heapStartMB: Math.round(m0.JSHeapUsedSize / 1e6), heapSlutMB: Math.round(m1.JSHeapUsedSize / 1e6), profile }
writeFileSync('/tmp/claude-1000/prof/alloc.json', JSON.stringify(ud))
console.log('gemt; GC:', ud.gcAntal, 'på', ud.gcS, 's', JSON.stringify(gcTyper))
await b.close()
