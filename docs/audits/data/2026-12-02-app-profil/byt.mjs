import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const cdp = await page.context().newCDPSession(page); await cdp.send('Performance.enable')
const klik = (t) => page.evaluate((t) => { const r = [...document.querySelectorAll('.session-item')].find((e) => e.textContent.includes(t)); if (!r) return false; (r.querySelector('button, a') ?? r).click(); return true }, t)
await klik('Separate bash-kald'); await page.waitForTimeout(3000)      // en anden samtale først
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
await cdp.send('Tracing.start', { categories: 'devtools.timeline', transferMode: 'ReportEvents' })
const t0 = Date.now(); await klik('Visuel QA af begge')
for (let i = 0; i < 160; i++) { if (await page.evaluate(() => document.querySelectorAll('.transcript > .msg-block').length).catch(() => 0) >= 30) break; await page.waitForTimeout(250) }
const tFoerste = Date.now() - t0
await page.waitForTimeout(4000)
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await klar
const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') tel.set(`${e.pid}:${e.tid}`, (tel.get(`${e.pid}:${e.tid}`) ?? 0) + 1)
const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]
const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const lange = E.filter((e) => e.name === 'RunTask' && e.dur > 50000).map((e) => Math.round(e.dur / 1000)).sort((a, b) => b - a)
const s = (re) => +(E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1e6).toFixed(2)
const m = Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
const st = await page.evaluate(() => ({ noder: document.querySelectorAll('*').length, beskeder: document.querySelectorAll('.transcript > .msg-block').length, svg: document.querySelectorAll('svg').length, knap: document.querySelector('.vis-aeldre-knap')?.textContent }))
console.log(JSON.stringify({ skiftTilFoersteBeskeder_ms: tFoerste, langeOpgaver_ms: lange.slice(0, 6), runTaskS: s(/^RunTask$/), scriptS: s(/^FunctionCall$/), layoutS: s(/^Layout$/), stilS: s(/^UpdateLayoutTree$/), gcS: s(/^MinorGC$|^MajorGC$|^V8.GC/), heapMB: Math.round(m.JSHeapUsedSize / 1e6), nodesMetric: m.Nodes, lyttere: m.JSEventListeners, ...st }))
await b.close()
