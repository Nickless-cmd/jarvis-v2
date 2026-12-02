/**
 * REGRESSIONSKONTROL for rundeidentiteten i Chromium-målingerne (`rundeliv.kor.mjs ... rk`).
 *
 * Invarianter (må gælde for en autoritativ strøm):
 *   I1  hver runde-id har præcis ÉN DOM-node (ingen remount) og hver node bærer ét id hele livet (en pladsholder uden id, der bliver til rundens linje, er samme node)
 *   I2  antallet af rundenoder = antallet af STRÆKNINGER med blokke (2/12-2026: runder uden tekst imellem er ÉN linje; en syntese lukker strækningen).
 *       `to-runder` har to strækninger (før og efter første syntese) selvom den har fire runder
 *   I3  en node der fødes uden at være aktiv, er mekanisk færdig (ingen foregiven aktivitet for runder afsluttet bag fronten)
 *   I4  ingen node er aktiv efter at dens efterfølger er begyndt (fødslen af næste runde-node) — aktiv linje overlever ikke sin efterfølger
 *
 * Negativ kontrol: de samme invarianter køres på de GAMLE målinger (uden identitet). De SKAL falde, ellers måler de ingenting.
 *   node rundeliv.invarianter.mjs <mappe-med-rk> <mappe-uden-rk>
 */
import { readFileSync, readdirSync } from 'node:fs'
const [, , rkDir, gammelDir] = process.argv
const SCRIPT_RUNDER = { 'tanke-foer': 3, 'tanke-mellem': 3, 'tanke-efter-tekst': 3, 'tanke-foer-svar': 2, 'to-runder': 2, 'mekanisk-foer-visuel': 3, 'kun-tanke': 1, 'egen-tekst-efterslaeb': 1 }
function tjek(fil) {
  const d = JSON.parse(readFileSync(fil)); const t0 = d.t0
  const noder = new Map()
  for (const f of d.frames) for (const i of f.items) {
    if (i.k !== 'runde') continue
    let n = noder.get(i.id)
    if (!n) { n = { id: i.id, rid: new Set(), foerst: f.t - t0, foedt: i.state, mekFoedt: i.mekFaerdig, aktivSidst: -1 }; noder.set(i.id, n) }
    if (i.rid) n.rid.add(i.rid) // pladsholderen (2/12-2026) har intet id, før første kald gør den til rundens linje
    if (i.state === 'active') n.aktivSidst = f.t - t0
  }
  const liste = [...noder.values()].sort((a, b) => a.foerst - b.foerst)
  const sc = d.meta?.script ?? d.spec
  const fund = {}
  const perRid = new Map()
  for (const n of liste) for (const r of n.rid) perRid.set(r, (perRid.get(r) ?? 0) + 1)
  fund.I1 = liste.every((n) => n.rid.size <= 1) && [...perRid.values()].every((c) => c === 1)
  // Forventet = runder med kald (+ turens første runde). En afsluttende tænkning uden kald får sin linje med først når visningen er færdig; uden pacing
  // sker det før foldet lukker, så én ekstra node er tilladt.
  fund.I2 = liste.length === SCRIPT_RUNDER[sc] || liste.length === SCRIPT_RUNDER[sc] + 1
  fund.I3 = liste.every((n) => n.foedt === 'active' || n.mekFoedt)
  fund.I4 = liste.every((n, k) => k === liste.length - 1 || n.aktivSidst <= liste[k + 1].foerst + 100)
  return { sc, pace: d.pace, antal: liste.length, ...fund }
}
const kor = (dir) => readdirSync(dir).filter((f) => f.endsWith('.json')).sort().map((f) => tjek(`${dir}/${f}`)).filter((r) => r.pace !== 'chat')
const vis = (rs) => rs.forEach((r) => console.log(`  ${r.sc.padEnd(22)} ${String(r.pace).padEnd(6)} noder ${r.antal} · I1 ${r.I1 ? 'ok' : 'FALD'} · I2 ${r.I2 ? 'ok' : 'FALD'} · I3 ${r.I3 ? 'ok' : 'FALD'} · I4 ${r.I4 ? 'ok' : 'FALD'}`))
const rk = kor(rkDir)
if (!rk.length) { console.error('INGEN kørsler i ' + rkDir + ': en tom mappe er ikke en bestået måling'); process.exit(1) }
console.log('AUTORITATIV STRØM (skal alle være ok):'); vis(rk)
const fejlRk = rk.filter((r) => !(r.I1 && r.I2 && r.I3 && r.I4)).length
let fejlNeg = 0
if (gammelDir) {
  const gl = kor(gammelDir)
  console.log('\nNEGATIV KONTROL, gamle målinger uden identitet (mindst én invariant SKAL falde):'); vis(gl)
  fejlNeg = gl.some((r) => !(r.I1 && r.I2 && r.I3 && r.I4)) ? 0 : 1
}
console.log(`\n${fejlRk ? fejlRk + ' autoritative kørsler bryder en invariant' : 'alle autoritative kørsler overholder invarianterne'}${gammelDir ? (fejlNeg ? ' · NEGATIV KONTROL FANDT INTET: invarianterne måler ikke' : ' · negativ kontrol fandt de gamle fejl') : ''}`)
process.exit(fejlRk || fejlNeg ? 1 : 0)
