import fs from 'node:fs'
import { SourceMapConsumer } from 'source-map-js'
const d = JSON.parse(fs.readFileSync('/tmp/claude-1000/prof/rå.json'))
const prof = d.profile
const smap = new SourceMapConsumer(JSON.parse(fs.readFileSync('dist/assets/index-DlJeYrbK.js.map')))
const nodes = new Map(prof.nodes.map((n) => [n.id, n]))
const selv = new Map()
for (let i = 0; i < prof.samples.length; i++) selv.set(prof.samples[i], (selv.get(prof.samples[i]) ?? 0) + (prof.timeDeltas[i] ?? 0))
const tot = [...selv.values()].reduce((a, b) => a + b, 0)
const navn = (n) => {
  const cf = n.callFrame
  let src = cf.url.split('/').pop() || '(native)'
  let fn = cf.functionName || '(anon)'
  if (/index-DlJeYrbK\.js$/.test(cf.url)) {
    const o = smap.originalPositionFor({ line: cf.lineNumber + 1, column: cf.columnNumber })
    if (o.source) { src = o.source.replace(/^.*\/src\//, 'src/') + ':' + o.line; fn = o.name || fn }
  }
  return `${fn} @ ${src}`
}
const perFn = new Map(), perFil = new Map()
for (const [id, us] of selv) {
  const n = nodes.get(id); const k = navn(n)
  perFn.set(k, (perFn.get(k) ?? 0) + us)
  const fil = k.split(' @ ')[1]?.replace(/:\d+$/, '') ?? '?'
  perFil.set(fil, (perFil.get(fil) ?? 0) + us)
}
const pct = (us) => (100 * us / tot).toFixed(1).padStart(5) + '%'
console.log('SAMPLET TID (profil):', (tot / 1e6).toFixed(1), 's')
console.log('\nTOP FUNKTIONER (selvtid):'); for (const [k, v] of [...perFn].sort((a, b) => b[1] - a[1]).slice(0, 22)) console.log(pct(v), (v / 1000).toFixed(0).padStart(6) + ' ms', k)
console.log('\nTOP FILER (selvtid):'); for (const [k, v] of [...perFil].sort((a, b) => b[1] - a[1]).slice(0, 14)) console.log(pct(v), (v / 1000).toFixed(0).padStart(6) + ' ms', k)
// Trace: layout/stil/paint på renderer main
const ev = d.ev
const trad = new Map(); for (const e of ev) if (e.ph === 'M' && e.name === 'thread_name') trad.set(`${e.pid}:${e.tid}`, e.args.name)
const main = [...trad].find(([, n]) => n === 'CrRendererMain')?.[0]
const E = ev.filter((e) => e.ph === 'X' && `${e.pid}:${e.tid}` === main)
const sum = (re) => E.filter((e) => re.test(e.name)).reduce((a, e) => a + e.dur, 0) / 1000
const n = (re) => E.filter((e) => re.test(e.name)).length
console.log('\nTRACE hovedtråd', main, 'hændelser', E.length)
for (const re of [/^RunTask$/, /^Layout$/, /^UpdateLayoutTree$/, /^Paint$/, /^PrePaint$/, /^Layerize$/, /^FireAnimationFrame$/, /^TimerFire$/, /^FunctionCall$/, /^RunMicrotasks$/, /^HitTest$/, /^EventDispatch$/, /^v8.callFunction$/, /^MinorGC$|^MajorGC$|^V8.GC/])
  console.log(String(re).padEnd(26), (sum(re) / 1000).toFixed(2).padStart(7) + ' s', String(n(re)).padStart(7), 'stk')
const L = E.filter((e) => e.name === 'Layout' && e.args?.beginData)
const dirty = L.map((e) => e.args.beginData.dirtyObjects), total = L.map((e) => e.args.beginData.totalObjects)
const med = (a) => a.sort((x, y) => x - y)[Math.floor(a.length / 2)]
console.log('\nLayout: antal', L.length, ' medianvarighed ms', med(L.map((e) => e.dur / 1000)).toFixed(2), ' median dirtyObjects', med([...dirty]), ' median totalObjects', med([...total]), ' andel partielle', (L.filter((e) => e.args.beginData.partialLayout).length / L.length).toFixed(2))
const top = [...L].sort((a, b) => b.dur - a.dur).slice(0, 3).map((e) => `${(e.dur / 1000).toFixed(1)}ms dirty=${e.args.beginData.dirtyObjects}/${e.args.beginData.totalObjects}`)
console.log('tungeste layouts:', top.join(' | '))
// layouts pr. sekund-fordeling
const t0 = Math.min(...E.map((e) => e.ts)); const sek = new Map()
for (const e of L) sek.set(Math.floor((e.ts - t0) / 1e6), (sek.get(Math.floor((e.ts - t0) / 1e6)) ?? 0) + 1)
console.log('layouts/s (første 12 s):', [...sek].sort((a, b) => a[0] - b[0]).slice(0, 12).map((x) => x[1]).join(' '))
