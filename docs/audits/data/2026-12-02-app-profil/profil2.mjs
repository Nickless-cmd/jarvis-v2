import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { writeFileSync } from 'node:fs'
const PORT = 'http://127.0.0.1:9333', SEK = Number(process.argv[2] ?? 45), VENT = Number(process.argv[3] ?? 1500)
const b = await chromium.connectOverCDP(PORT)
const side = () => b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
let page = side(); const ud = { }
const aktivTur = () => page.evaluate(() => Boolean(document.querySelector('.rv-arbejdsrunde[data-aktiv-runde], [data-koerer], .streaming-word-tail'))).catch(() => false)
const metr = async (cdp) => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))

// ── FASE 1: INDLÆSNING (genindlæs siden og mål forløbet) ─────────────────────────────────────────────
{
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Page.enable'); await cdp.send('Performance.enable')
  const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
  await cdp.send('Tracing.start', { categories: 'devtools.timeline,disabled-by-default-devtools.timeline,loading,blink.user_timing', transferMode: 'ReportEvents' })
  const t0 = Date.now()
  await page.reload({ waitUntil: 'domcontentloaded' })
  const kurve = []
  for (let i = 0; i < 40; i++) {
    kurve.push(await page.evaluate(() => ({ t: Math.round(performance.now()), noder: document.querySelectorAll('*').length, runder: document.querySelectorAll('.rv-arbejdsrunde').length, msgs: document.querySelectorAll('.msg-block, .msg-row, [data-message-id]').length })).catch(() => null))
    await page.waitForTimeout(250)
  }
  const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await klar
  const m = await metr(cdp)
  const nav = await page.evaluate(() => { const n = performance.getEntriesByType('navigation')[0]; const fcp = performance.getEntriesByName('first-contentful-paint')[0]; return { dcl: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd), fcp: fcp ? Math.round(fcp.startTime) : null } })
  const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') { const k = `${e.pid}:${e.tid}`; tel.set(k, (tel.get(k) ?? 0) + 1) }
  const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]
  const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
  const s = (re) => E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1e6
  const lange = E.filter((e) => e.name === 'RunTask' && e.dur > 50000).map((e) => Math.round(e.dur / 1000)).sort((a, b) => b - a)
  const t0m = Math.min(...E.map((e) => e.ts)), slut = Math.max(...E.map((e) => e.ts + (e.dur ?? 0)))
  const sek = new Map(); for (const e of E.filter((e) => e.name === 'RunTask')) { const k = Math.floor((e.ts - t0m) / 1e6); sek.set(k, (sek.get(k) ?? 0) + e.dur / 1e6) }
  ud.indlaesning = { nav, kurve: kurve.filter(Boolean).filter((_, i) => i % 4 === 0), vindueS: ((slut - t0m) / 1e6).toFixed(1), runTask: s(/^RunTask$/), layout: s(/^Layout$/), stil: s(/^UpdateLayoutTree$/), paint: s(/^Paint$|^PrePaint$|^Layerize$/), script: s(/^FunctionCall$|^EvaluateScript$|^v8.compile$|^V8.Compile/), parse: s(/^ParseHTML$|^v8.parseOnBackground$/), gc: s(/^MinorGC$|^MajorGC$|^V8.GC/), langeOpgaver: lange.slice(0, 8), antalLange: lange.length, optagetPrSek: [...sek].sort((a, b) => a[0] - b[0]).slice(0, 12).map((x) => +x[1].toFixed(2)), layoutCount: m.LayoutCount, styleCount: m.RecalcStyleCount, heapMB: Math.round(m.JSHeapUsedSize / 1e6), noder: m.Nodes, lyttere: m.JSEventListeners }
  console.log('INDLÆSNING', JSON.stringify(ud.indlaesning))
  await cdp.detach()
}
page = side()

// ── DOM-LEGEMET: hvad fylder, og hvad er faktisk med i layout ────────────────────────────────────────
ud.dom = await page.evaluate(() => {
  const alle = [...document.querySelectorAll('*')]
  const tael = (sel) => document.querySelector(sel)?.querySelectorAll('*').length ?? 0
  const cv = alle.filter((e) => { const c = getComputedStyle(e).contentVisibility; return c && c !== 'visible' }).length
  const skjult = alle.filter((e) => e.offsetParent === null && getComputedStyle(e).position !== 'fixed' && getComputedStyle(e).display !== 'contents').length
  const sider = [...document.querySelectorAll('[class*=sidebar], .sessions')].slice(0, 1).map((e) => e.querySelectorAll('*').length)[0] ?? 0
  const scroll = document.querySelector('#scroll, .chat-scroll, [class*=transcript]')
  const beskeder = document.querySelectorAll('.msg-block').length
  const pr = (re) => alle.filter((e) => typeof e.className === 'string' && re.test(e.className)).length
  return { noderIalt: alle.length, sidebar: sider, beskeder, rundelinjer: pr(/(^| )rv-arbejdsrunde( |$)/), markdownNoder: pr(/markdown|md-/), kodeblokke: document.querySelectorAll('pre').length, contentVisibilityIkkeSynlig: cv, ikkeIlayout: skjult, tabeller: document.querySelectorAll('table').length, svg: document.querySelectorAll('svg').length, billeder: document.querySelectorAll('img').length, scrollHoejde: scroll ? scroll.scrollHeight : null, topKlasser: Object.entries(alle.reduce((a, e) => { const c = typeof e.className === 'string' ? e.className.split(/\s+/)[0] : ''; if (c) a[c] = (a[c] ?? 0) + 1; return a }, {})).sort((a, b) => b[1] - a[1]).slice(0, 14) }
})
console.log('DOM', JSON.stringify(ud.dom))

// ── FASE 2: vent på en tur, profilér, A/B ────────────────────────────────────────────────────────────
const t0 = Date.now(); while (Date.now() - t0 < VENT * 1000 && !(await aktivTur())) await page.waitForTimeout(500)
if (!(await aktivTur())) { console.log('ingen tur set'); writeFileSync('/tmp/claude-1000/prof/ud2.json', JSON.stringify(ud)); process.exit(2) }
console.log('tur set — profilerer', new Date().toISOString())
const cdp = await page.context().newCDPSession(page)
await cdp.send('Performance.enable'); await cdp.send('Profiler.enable'); await cdp.send('Profiler.setSamplingInterval', { interval: 500 })
const ev = []; cdp.on('Tracing.dataCollected', (d) => ev.push(...d.value))
const m0 = await metr(cdp)
await cdp.send('Profiler.start')
await cdp.send('Tracing.start', { categories: 'devtools.timeline,disabled-by-default-devtools.timeline,v8.execute', transferMode: 'ReportEvents' })
await page.waitForTimeout(SEK * 1000)
const klar = new Promise((r) => cdp.once('Tracing.tracingComplete', r))
const { profile } = await cdp.send('Profiler.stop'); await cdp.send('Tracing.end'); await klar
const m1 = await metr(cdp)
const tel = new Map(); for (const e of ev) if (e.ph === 'X' && e.name === 'Layout') { const k = `${e.pid}:${e.tid}`; tel.set(k, (tel.get(k) ?? 0) + 1) }
const main = [...tel].sort((a, b) => b[1] - a[1])[0]?.[0]
const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const s = (re) => E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1e6
const n = (re) => E.filter((e) => re.test(e.name)).length
const L = E.filter((e) => e.name === 'Layout' && e.args?.beginData)
const med = (a) => a.sort((x, y) => x - y)[Math.floor(a.length / 2)]
const vindue = (profile.endTime - profile.startTime) / 1e6
const selv = new Map(); for (let i = 0; i < profile.samples.length; i++) selv.set(profile.samples[i], (selv.get(profile.samples[i]) ?? 0) + profile.timeDeltas[i])
const nodes = new Map(profile.nodes.map((x) => [x.id, x])); let program = 0, idle = 0, gcP = 0, tot = 0
for (const [id, us] of selv) { tot += us; const fn = nodes.get(id).callFrame.functionName; if (fn === '(program)') program += us; else if (fn === '(idle)') idle += us; else if (fn === '(garbage collector)') gcP += us }
ud.tur = { vindueS: +vindue.toFixed(1), optaget: +(s(/^RunTask$/) / vindue).toFixed(3), layoutS: +s(/^Layout$/).toFixed(2), antalLayout: n(/^Layout$/), layoutPrS: +(n(/^Layout$/) / vindue).toFixed(0), medianLayoutMs: +(med(L.map((e) => e.dur / 1000)) ?? 0).toFixed(2), medianDirty: med(L.map((e) => e.args.beginData.dirtyObjects)), medianTotal: med(L.map((e) => e.args.beginData.totalObjects)), stilS: +s(/^UpdateLayoutTree$/).toFixed(2), paintS: +s(/^Paint$/).toFixed(2), prePaintS: +s(/^PrePaint$/).toFixed(2), layerizeS: +s(/^Layerize$/).toFixed(2), paintPrS: +(n(/^Paint$/) / vindue).toFixed(0), scriptS: +s(/^FunctionCall$/).toFixed(2), gcS: +s(/^MinorGC$|^MajorGC$|^V8.GC/).toFixed(2), gcAntal: n(/^MinorGC$|^MajorGC$|^V8.GC/), animFrames: n(/^FireAnimationFrame$/), profilProgramAndel: +(program / tot).toFixed(3), profilIdleAndel: +(idle / tot).toFixed(3), heapMB: Math.round(m1.JSHeapUsedSize / 1e6), nodes: m1.Nodes, lyttere: m1.JSEventListeners }
console.log('TUR', JSON.stringify(ud.tur))
// kørende animationer
ud.animationer = await page.evaluate(() => {
  const LAYOUT = /^(width|height|min|max|margin|padding|top|left|right|bottom|font|lineHeight|flex|gap|borderWidth|inset|grid|display|position|letterSpacing)/
  const g = new Map()
  for (const a of document.getAnimations()) { const e = a.effect, t = e?.target; if (!t) continue
    const props = new Set(); try { for (const k of e.getKeyframes()) for (const p of Object.keys(k)) if (!['offset', 'easing', 'composite', 'computedOffset'].includes(p)) props.add(p) } catch {}
    const navn = a.animationName || ('transition:' + a.transitionProperty) || 'web'; const k = `${navn}|${[...props].join(',')}|${t.tagName.toLowerCase()}.${String(t.className?.baseVal ?? t.className).split(/\s+/)[0]}`
    const o = g.get(k) ?? { antal: 0, layout: [...props].some((p) => LAYOUT.test(p)), uendelig: String(e.getComputedTiming().iterations) === 'Infinity' }; o.antal++; g.set(k, o) }
  return [...g].map(([k, v]) => ({ k, ...v })).sort((a, b) => b.antal - a.antal).slice(0, 16)
})
console.log('ANIM', JSON.stringify(ud.animationer))
// A/B i den kørende app
const ab = []
const vind = async (navn, css, sek = 5) => {
  let h; if (css) h = await page.addStyleTag({ content: css })
  await page.waitForTimeout(400); const a = await metr(cdp); await page.waitForTimeout(sek * 1000); const z = await metr(cdp); if (h) await h.evaluate((e) => e.remove())
  const r = { navn, aktiv: await aktivTur(), layoutPrS: +((z.LayoutCount - a.LayoutCount) / sek).toFixed(0), hovedtraad: +((z.TaskDuration - a.TaskDuration) / sek).toFixed(2), layout: +((z.LayoutDuration - a.LayoutDuration) / sek).toFixed(2), stil: +((z.RecalcStyleDuration - a.RecalcStyleDuration) / sek).toFixed(2), script: +((z.ScriptDuration - a.ScriptDuration) / sek).toFixed(2) }
  ab.push(r); console.log('AB', JSON.stringify(r))
}
await vind('som den er')
await vind('alle CSS-animationer fra', '*, *::before, *::after { animation: none !important; }')
await vind('shimmer + glimt fra', '.shimmer, .shimmer *, [class*=glimt], .rv-turC * { animation: none !important; }')
await vind('klokke (glow+ring) fra', '.klokke, .klokke * { animation: none !important; }')
await vind('puls-bjælker fra', '.jarvis-bars i { animation: none !important; }')
await vind('alt undtagen puls-bjælker fra', '*:not(.jarvis-bars i), *::before, *::after { animation: none !important; }')
await vind('ældre beskeder skjult (kun den levende)', '.msg-block:not(:last-of-type) { display: none !important; }')
await vind('som den er (igen)')
ud.ab = ab
writeFileSync('/tmp/claude-1000/prof/ud2.json', JSON.stringify(ud))
console.log('færdig')
await b.close()
