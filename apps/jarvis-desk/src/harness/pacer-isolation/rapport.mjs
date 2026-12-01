/**
 * Samler Soft-simuleringen og de rigtige referencehooks i sammenlignende tabeller.
 *   node rapport.mjs <soft.json> <ref.json>
 */
import { readFileSync } from 'node:fs'
import { maal, _ved, _vinduer, pct, mean, r, indsvingning } from './metrics.mjs'
const [, , softFil, refFil] = process.argv
const soft = JSON.parse(readFileSync(softFil)), ref = JSON.parse(readFileSync(refFil))

const total = (plan) => plan.reduce((s, [, n]) => s + n, 0)
console.log('## Sanity: når alle serier hele teksten?')
for (const p of ['chat', 'code']) {
  const mangler = Object.entries(ref[p]).filter(([, v]) => v.serie.at(-1).shown < total(v.plan)).map(([n]) => n)
  console.log(`  ${p}: ${Object.keys(ref[p]).length} planer, ${mangler.length} når ikke i mål ${mangler.join('; ')}`)
}

console.log('\n## B0. Tempokurve gennem én syntese (tegn/s i 500 ms-bins fra første levering): soft | chat | code')
for (const navn of Object.keys(soft.profiler)) {
  const plan = soft.profiler[navn].plan
  const serier = { soft: soft.profiler[navn].serie, chat: ref.chat[navn].serie, code: ref.code[navn].serie }
  console.log('\n' + navn)
  for (const k of ['soft', 'chat', 'code']) {
    const bins = []
    for (let a = plan[0][0]; a < plan[0][0] + 9000; a += 500) { const d = (_ved(serien(k), a + 500) - _ved(serien(k), a)) * 2; bins.push(d) }
    function serien(x) { return serier[x] }
    const m = maal(plan, serier[k])
    console.log('  ' + k.padEnd(5) + bins.map((b) => String(b).padStart(5)).join('') + `   | lag p95 ${m.lagP95}  afløb ${m.afloebMs} ms`)
  }
}

const RYT = Object.keys(soft.rytme)
const felter = ['cvUd', 'gain', 'tempoMedian', 'tempoP95', 'spidsFaktor', 'cv50', 'lagMiddel', 'lagP95', 'afloebMs']
console.log('\n## A. Fremvisningsrytme pr. leveringsplan: Soft (rigtig funktion, branch) | Chat (rigtig hook, main) | Code-standard (rigtig hook, main)')
for (const navn of RYT) {
  const plan = ref.chat[navn].plan
  const m = { soft: soft.rytme[navn], chat: maal(plan, ref.chat[navn].serie), code: maal(plan, ref.code[navn].serie) }
  console.log(`\n${navn}  (ind-CV ${m.soft.cvInd})`)
  console.log('  ' + 'pacer'.padEnd(7) + felter.map((f) => f.padStart(12)).join(''))
  for (const k of ['soft', 'chat', 'code']) console.log('  ' + k.padEnd(7) + felter.map((f) => String(m[k][f] ?? '-').padStart(12)).join(''))
}

console.log('\n## C-ref. Hukommelse efter impuls 1200 tegn: halen 10–40 s')
console.log('plan'.padEnd(34) + ['pacer', 'overskud', 'cv50', 'lag middel', 'lag p95', 'indsvingning'].map((x) => x.padStart(13)).join(''))
for (const navn of Object.keys(ref.chat).filter((n) => n.startsWith('impuls'))) {
  const dele = navn.split(' '), cps = dele[3], gab = dele[6]
  const hale = (serie, plan) => {
    const t10 = serie.find((p) => p.t >= 10000)?.shown ?? 0
    const sh = serie.filter((p) => p.t >= 10000).map((p) => ({ t: p.t - 10000, shown: p.shown - t10 }))
    const pl = plan.filter(([t]) => t >= 10000).map(([t, n]) => [t - 10000, n])
    const m = maal(pl, sh)
    const v = _vinduer(null, 10000, 40000, (t) => _ved(serie, t))
    // forsinkelse efter 10 s
    const kum = []; let s = 0; for (const [t, n] of plan) { s += n; kum.push([t, s]) }
    const arrVed = (tt) => { let v = 0; for (const [t2, k] of kum) { if (t2 <= tt) v = k; else break } return v }
    const lag = serie.filter((p) => p.t >= 10000 && p.t <= 40000 && p.shown > 0 && arrVed(p.t) > p.shown).map((p) => p.t - (kum.find(([, k]) => k >= p.shown + 1)?.[0] ?? p.t))
    return { overskud: r(pct(v, 0.5) / Number(cps)), cv50: m.cv50, lagM: r(mean(lag), 0), lagP: r(pct(lag, 0.95), 0), ind: indsvingning(serie, 0, Math.max(Number(cps), 48), 40000) }
  }
  const rows = [['soft', soft.hukommelse.find((x) => x.impuls === 1200 && x.efterCps === Number(cps) && x.pakkegabMs === Number(gab) && x.variant === 'produktion')]]
  const out = []
  if (rows[0][1]) { const x = rows[0][1]; out.push(['soft', x.overskudsfaktor, x.hale.cv50, x.lagEfter10s.middel, x.lagEfter10s.p95, x.indsvingningMs]) }
  for (const k of ['chat', 'code']) { const h = hale(ref[k][navn].serie, ref[k][navn].plan); out.push([k, h.overskud, h.cv50, h.lagM, h.lagP, h.ind]) }
  for (const o of out) console.log(navn.padEnd(34) + o.map((x) => String(x ?? 'aldrig').padStart(13)).join(''))
}
