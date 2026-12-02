import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const cdp = await page.context().newCDPSession(page); await cdp.send('Performance.enable'); await cdp.send('Page.enable')
const ud = {}
const maal = () => page.evaluate(() => ({ noder: document.querySelectorAll('*').length, beskeder: document.querySelectorAll('.transcript > .msg-block').length, svg: document.querySelectorAll('svg').length, knap: document.querySelector('.vis-aeldre-knap')?.textContent ?? null, scrollTop: Math.round(document.querySelector('.transcript')?.scrollTop ?? -1), scrollH: document.querySelector('.transcript')?.scrollHeight ?? -1 }))
const metr = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
// 1. indlæsning
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
await cdp.send('Tracing.start', { categories: 'devtools.timeline', transferMode: 'ReportEvents' })
await page.reload({ waitUntil: 'domcontentloaded' })
await page.waitForSelector('.transcript .msg-block', { timeout: 40000 }).catch(() => {})
const kurve = []; for (let i = 0; i < 30; i++) { kurve.push(await maal().catch(() => null)); await page.waitForTimeout(250) }
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await klar
const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') tel.set(`${e.pid}:${e.tid}`, (tel.get(`${e.pid}:${e.tid}`) ?? 0) + 1)
const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]
const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const lange = E.filter((e) => e.name === 'RunTask' && e.dur > 50000).map((e) => Math.round(e.dur / 1000)).sort((a, b) => b - a)
const s = (re) => +(E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1e6).toFixed(2)
const m = await metr()
ud.indlaesning = { efter8s: kurve.at(-1), langeOpgaver: lange.slice(0, 6), runTaskS: s(/^RunTask$/), scriptS: s(/^FunctionCall$/), gcS: s(/^MinorGC$|^MajorGC$|^V8.GC/), heapMB: Math.round(m.JSHeapUsedSize / 1e6), nodesMetric: m.Nodes, lyttere: m.JSEventListeners, kurve: kurve.filter(Boolean).filter((_, i) => i % 5 === 0) }
console.log('INDLÆSNING', JSON.stringify(ud.indlaesning))
// 2. klik «Vis ældre»: rullepositionen skal holdes
await page.evaluate(() => { const c = document.querySelector('.transcript'); c.scrollTop = 0 }); await page.waitForTimeout(600)
const foer = await page.evaluate(() => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const el = [...c.querySelectorAll(':scope > .msg-block')].find((e) => e.getBoundingClientRect().bottom > top + 40); return { id: el?.getAttribute('data-rail-id'), forskydning: Math.round(el.getBoundingClientRect().top - top), antal: c.querySelectorAll(':scope > .msg-block').length } })
await page.evaluate(() => document.querySelector('.vis-aeldre-knap')?.click()); await page.waitForTimeout(700)
const efter = await page.evaluate((id) => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const el = c.querySelector(`[data-rail-id="${CSS.escape(id)}"]`); return { findes: Boolean(el), forskydning: el ? Math.round(el.getBoundingClientRect().top - top) : null, antal: c.querySelectorAll(':scope > .msg-block').length } }, foer.id)
ud.positionHoldt = { foer, efter, driftPx: efter.forskydning === null ? null : efter.forskydning - foer.forskydning }
console.log('POSITION', JSON.stringify(ud.positionHoldt))
// 3. rulning mod toppen henter automatisk ind (til alt er hentet)
let sidste = -1, runder = 0
for (; runder < 40; runder++) {
  await page.evaluate(() => { document.querySelector('.transcript').scrollTop = 0 }); await page.waitForTimeout(500)
  const x = await maal(); if (x.beskeder === sidste && !x.knap) break; sidste = x.beskeder
}
ud.alleHentet = { runder, ...(await maal()) }
console.log('ALT HENTET', JSON.stringify(ud.alleHentet))
// 4. rail-hop til en ældre besked efter en ny indlæsning
await page.reload({ waitUntil: 'domcontentloaded' }); await page.waitForSelector('.transcript .msg-block', { timeout: 40000 }).catch(() => {}); await page.waitForTimeout(3000)
const rail = await page.evaluate(() => { const r = [...document.querySelectorAll('nav[aria-label="Spring til besked"] button')]; return { antal: r.length } })
if (rail.antal > 1) {
  const foerH = await maal()
  await page.evaluate(() => document.querySelectorAll('nav[aria-label="Spring til besked"] button')[0].click()); await page.waitForTimeout(2500)
  const e = await page.evaluate(() => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const ids = [...c.querySelectorAll(':scope > .msg-block')].map((x) => x.getAttribute('data-rail-id')); const f = c.querySelector(':scope > .msg-block'); const r = f.getBoundingClientRect(); return { scrollTop: Math.round(c.scrollTop), foersteBeskedTop: Math.round(r.top - top), antal: ids.length } })
  ud.railHop = { rail, foer: foerH.beskeder, efter: e }
} else ud.railHop = { rail }
console.log('RAIL', JSON.stringify(ud.railHop))
import('node:fs').then((f) => f.writeFileSync('/tmp/claude-1000/prof/ud3.json', JSON.stringify(ud)))
await b.close()
