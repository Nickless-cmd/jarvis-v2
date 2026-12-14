import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const cdp = await page.context().newCDPSession(page); await cdp.send('Performance.enable')
const erChat = () => page.evaluate(() => [...document.querySelectorAll('button')].some((e) => (e.getAttribute('aria-label') || '') === 'Forrige tilstand: Code'))
if (!(await erChat())) { await page.evaluate(() => [...document.querySelectorAll('button')].find((e) => (e.getAttribute('aria-label') || '').startsWith('Næste tilstand'))?.click()); await page.waitForTimeout(3000) }
const maal = () => page.evaluate(() => ({ noder: document.querySelectorAll('*').length, beskeder: document.querySelectorAll('.transcript > .msg-block').length, svg: document.querySelectorAll('svg').length, knap: document.querySelector('.vis-aeldre-knap')?.textContent ?? null, scrollTop: Math.round(document.querySelector('.transcript')?.scrollTop ?? -1) }))
const metr = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
const klik = (t) => page.evaluate((t) => { const r = [...document.querySelectorAll('.session-item')].find((e) => e.textContent.includes(t)); if (!r) return false; (r.querySelector('button, a') ?? r).click(); return true }, t)
const ud = {}
// skift væk og tilbage med spor: mål monteringen af den lange samtale
await klik('Hent git log og vejret'); await page.waitForTimeout(3000)
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
await cdp.send('Tracing.start', { categories: 'devtools.timeline', transferMode: 'ReportEvents' })
const t0 = Date.now(); await klik('Discord DM')
for (let i = 0; i < 160; i++) { if ((await page.evaluate(() => document.querySelectorAll('.transcript > .msg-block').length).catch(() => 0)) >= 20) break; await page.waitForTimeout(250) }
const tF = Date.now() - t0; await page.waitForTimeout(4000)
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await klar
const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') tel.set(`${e.pid}:${e.tid}`, (tel.get(`${e.pid}:${e.tid}`) ?? 0) + 1)
const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]; const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const lange = E.filter((e) => e.name === 'RunTask' && e.dur > 50000).map((e) => Math.round(e.dur / 1000)).sort((a, b) => b - a)
const s = (re) => +(E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1e6).toFixed(2)
const m = await metr()
ud.skift = { skiftTilFoersteBeskeder_ms: tF, langeOpgaver_ms: lange.slice(0, 5), scriptS: s(/^FunctionCall$/), gcS: s(/^MinorGC$|^MajorGC$|^V8.GC/), heapMB: Math.round(m.JSHeapUsedSize / 1e6), nodesMetric: m.Nodes, lyttere: m.JSEventListeners, ...(await maal()) }
console.log('SKIFT', JSON.stringify(ud.skift))
// position ved udvidelse
await page.evaluate(() => { document.querySelector('.transcript').scrollTop = 0 }); await page.waitForTimeout(700)
const foer = await page.evaluate(() => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const el = [...c.querySelectorAll(':scope > .msg-block')].find((e) => e.getBoundingClientRect().bottom > top + 40); return { id: el.getAttribute('data-rail-id'), forskydning: Math.round(el.getBoundingClientRect().top - top), antal: c.querySelectorAll(':scope > .msg-block').length } })
await page.evaluate(() => document.querySelector('.vis-aeldre-knap')?.click()); await page.waitForTimeout(800)
const efter = await page.evaluate((id) => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const el = c.querySelector(`[data-rail-id="${CSS.escape(id)}"]`); return { findes: Boolean(el), forskydning: el ? Math.round(el.getBoundingClientRect().top - top) : null, antal: c.querySelectorAll(':scope > .msg-block').length } }, foer.id)
ud.position = { foer, efter, driftPx: efter.forskydning === null ? null : efter.forskydning - foer.forskydning }
console.log('POSITION', JSON.stringify(ud.position))
let sidste = -1, r = 0
for (; r < 60; r++) { await page.evaluate(() => { document.querySelector('.transcript').scrollTop = 0 }); await page.waitForTimeout(500); const x = await maal(); if (x.beskeder === sidste && !x.knap) break; sidste = x.beskeder }
ud.alleHentet = { runder: r, ...(await maal()) }
console.log('ALT HENTET', JSON.stringify(ud.alleHentet))
// rail-hop: skift væk og tilbage, klik den ældste række
await klik('Hent git log og vejret'); await page.waitForTimeout(2500); await klik('Discord DM'); await page.waitForTimeout(3500)
const rail = await page.evaluate(() => document.querySelectorAll('nav[aria-label="Spring til besked"] button').length)
if (rail > 1) {
  await page.evaluate(() => document.querySelectorAll('nav[aria-label="Spring til besked"] button')[0].click()); await page.waitForTimeout(2800)
  ud.railHop = { rail, ...(await page.evaluate(() => { const c = document.querySelector('.transcript'); const top = c.getBoundingClientRect().top; const f = c.querySelector(':scope > .msg-block'); return { scrollTop: Math.round(c.scrollTop), foersteBeskedTop: Math.round(f.getBoundingClientRect().top - top), antal: c.querySelectorAll(':scope > .msg-block').length } })) }
} else ud.railHop = { rail }
console.log('RAIL', JSON.stringify(ud.railHop))
import('node:fs').then((f) => f.writeFileSync('/tmp/claude-1000/prof/ud-chat.json', JSON.stringify(ud)))
await b.close()
