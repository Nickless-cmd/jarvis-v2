/**
 * Samler kandidat-forsøget i tabeller.   node kandidater.rapport.mjs <kandidater.json> <ref2.json>
 *
 * Responsivitet bedømmes mod Chat Modes egen forsinkelse (rigtig hook, samme planer) — den fungerer
 * tilfredsstillende i den faktiske brugeroplevelse og er derfor budgettet. Ingen kandidat vælges her:
 * rapporten viser afvejningen, ikke en vinder.
 */
import { readFileSync } from 'node:fs'
import { maal, dynamik, responsivitet, burstAndel, pct } from './metrics.mjs'
const d = JSON.parse(readFileSync(process.argv[2]))
const ref = JSON.parse(readFileSync(process.argv[3]))
const P = Object.keys(d.resultat.K)
const f = (x, n = 2) => (x === null || x === undefined || !Number.isFinite(x) ? '–' : String(Math.round(x * 10 ** n) / 10 ** n))
const med = (a) => pct(a.filter(Number.isFinite), 0.5)

// Chat som reference på de samme planer
const chat = {}
for (const p of P) {
  const rr = ref.chat[p]
  chat[p] = { ...maal(rr.plan, rr.serie), ...dynamik(rr.serie, rr.plan), ...responsivitet(rr.serie, rr.plan), burstAndel: burstAndel(rr.serie, rr.plan) }
}

function opsummer(c) {
  const rr = d.resultat[c]
  const tr = rr['skiftende kildetempo: trapper 100→300→100→500→100']
  const im = rr['gentagne impulser oven på 90 tegn/s']
  const burst = P.map((p) => rr[p].burstAndel).filter(Number.isFinite)
  const iBudget = P.filter((p) => rr[p].lagP95 <= chat[p].lagP95 && rr[p].afloebMax <= chat[p].afloebMax + 200).length
  return {
    c, lag: med(P.map((p) => rr[p].lagP95)), lagMid: med(P.map((p) => rr[p].lagMiddel)), hale: med(P.map((p) => rr[p].afloebMax)),
    cv: med(P.map((p) => rr[p].cv50)), acc: med(P.map((p) => rr[p].accP95)), hug: (burst.reduce((s, x) => s + x, 0) / burst.length) * 100,
    foerste: Math.max(...P.map((p) => rr[p].foersteTegnMax)),
    over: tr.overshootMax, sett: tr.settlingMax, rise: tr.stigetidMed, gen: im.genopretningMax, genU: im.genopretningUnstabil, budget: iBudget,
  }
}
const alle = d.katalog.map(opsummer)
for (const o of alle) { o.k100 = d.kontrakt[o.c].dump100; o.k400 = d.kontrakt[o.c].dump400 }
const roligt = (o) => o.k100 >= 1900
const K = alle.find((o) => o.c === 'K')
const chatO = {
  c: 'CHAT (ref)', lag: med(P.map((p) => chat[p].lagP95)), lagMid: med(P.map((p) => chat[p].lagMiddel)), hale: med(P.map((p) => chat[p].afloebMax)),
  cv: med(P.map((p) => chat[p].cv50)), acc: med(P.map((p) => chat[p].accP95)), hug: (P.map((p) => chat[p].burstAndel).filter(Number.isFinite).reduce((s, x) => s + x, 0) / P.map((p) => chat[p].burstAndel).filter(Number.isFinite).length) * 100,
  foerste: Math.max(...P.map((p) => chat[p].foersteTegnMax)), budget: P.length,
}
const hdr = ['konfig'.padEnd(17), '100tegn s'.padStart(10), 'lagP95'.padStart(7), 'lagMid'.padStart(7), 'hale'.padStart(6), '1.tegn'.padStart(7), 'cv50'.padStart(6), 'acc'.padStart(6), 'hug%'.padStart(6), 'overshoot'.padStart(10), 'settling'.padStart(9), 'stige50'.padStart(8), 'genopr'.padStart(7), 'ustab.'.padStart(7), 'ibudget'.padStart(8)].join('')
const linje = (o, mark = '') => [o.c.padEnd(17), (o.k100 === undefined ? '–' : f(o.k100 / 1000)).padStart(10), f(o.lag, 0).padStart(7), f(o.lagMid, 0).padStart(7), f(o.hale, 0).padStart(6), f(o.foerste, 0).padStart(7), f(o.cv).padStart(6), f(o.acc, 0).padStart(6), f(o.hug, 0).padStart(6), f(o.over).padStart(10), f(o.sett, 0).padStart(9), f(o.rise, 0).padStart(8), f(o.gen, 0).padStart(7), String(o.genU ?? '–').padStart(7), `${o.budget}/${P.length}`.padStart(8)].join('') + mark

console.log('## 1. KONTROL (Soft) og CHAT (rigtig hook) pr. plan')
console.log('plan'.padEnd(52) + ['', 'cv50', 'accP95', 'lagMid', 'lagP95', '1.tegn', 'afløbMax', 'hug%'].map((x) => x.padStart(9)).join(''))
for (const p of P) {
  const k = d.resultat.K[p], c = chat[p]
  console.log(p.padEnd(52) + 'K   '.padStart(9) + [k.cv50, k.accP95, k.lagMiddel, k.lagP95, k.foersteTegnMax, k.afloebMax, f((k.burstAndel ?? NaN) * 100, 0)].map((x) => String(x ?? '–').padStart(9)).join(''))
  console.log(''.padEnd(52) + 'Chat'.padStart(9) + [c.cv50, c.accP95, c.lagMiddel, c.lagP95, c.foersteTegnMax, c.afloebMax, f((c.burstAndel ?? NaN) * 100, 0)].map((x) => String(x ?? '–').padStart(9)).join(''))
}

console.log('\n## 2. Aggregeret (median over de 11 planer; lag/hale i ms). «ibudget» = antal planer hvor lag p95 ≤ Chats og hale ≤ Chats + 200 ms.')
console.log(hdr)
console.log(linje(K, '   ← KONTROL (Soft uændret)'))
console.log(linje(chatO, '   ← Chat Mode, rigtig hook'))
console.log('\n### Én mekanisme ad gangen')
for (const c of ['M05', 'M1', 'M2', 'M4', 'SP03', 'SP06', 'SP10', 'SP06-t05', 'SP06-t2', 'SP06-f03', 'SP06-f06', 'SP06-t05-f06', 'SP03-t05-f06', 'K+R1', 'K+R2', 'K+R1s', 'K+G03', 'K+G06']) console.log(linje(alle.find((x) => x.c === c)))

// Pareto over (lag, hale, cv, acc, hug) med 3 % tolerance mod støj
const mal = (o) => [o.lag, o.hale, o.cv, o.acc, o.hug]
const dominerer = (a, b) => { const x = mal(a), y = mal(b); return x.every((v, i) => v <= y[i] * 1.03 + 1) && x.some((v, i) => v < y[i] * 0.97 - 1) }
const front = alle.filter((o) => !alle.some((p) => p !== o && dominerer(p, o)))
console.log(`\n## 3. Pareto-front over (lag p95, hale, cv50, acceleration, hug%) — ${front.length} af ${alle.length} konfigurationer er ikke domineret`)
console.log(hdr)
for (const o of [...front].sort((a, b) => a.lag - b.lag)) console.log(linje(o))

console.log('\n## 4. Dominerer kontrollen noget? Konfigurationer der er bedre end kontrollen på ALLE fem mål (tolerance 3 %):')
const bedre = alle.filter((o) => o !== K && dominerer(o, K))
console.log(bedre.length ? bedre.map((o) => o.c).join(', ') : '  ingen')
console.log('Konfigurationer kontrollen dominerer (dårligere på alle fem):', alle.filter((o) => o !== K && dominerer(K, o)).length, 'af', alle.length - 1)

console.log('\n## 4b. KONTRAKTEN «100 tegn ruller roligt (> 1,9 s)» (paceRate.ts). Konfigurationer der BRYDER den:')
console.log(' ', alle.filter((o) => !roligt(o)).map((o) => o.c + '(' + f(o.k100 / 1000) + ' s)').join(', ') || 'ingen')
console.log(`  ${alle.filter(roligt).length} af ${alle.length} overholder kontrakten (kontrol: ${f(d.kontrakt.K.dump100 / 1000)} s)`)
console.log('\n### Pareto-front KUN blandt konfigurationer der overholder «roligt»-kontrakten')
const frontR = alle.filter(roligt).filter((o, _, arr) => !arr.some((p) => p !== o && dominerer(p, o)))
console.log(hdr)
for (const o of [...frontR].sort((a, b) => a.lag - b.lag)) console.log(linje(o))
console.log('\n## 5. Inden for Chats budget på alle planer, sorteret efter glathed (cv50 × acceleration):')
console.log(hdr)
for (const o of alle.filter((x) => x.budget === P.length).sort((a, b) => a.cv * a.acc - b.cv * b.acc).slice(0, 10)) console.log(linje(o))
if (!alle.some((x) => x.budget === P.length)) console.log('  ingen konfiguration holder Chats budget på alle planer; bedste antal:', Math.max(...alle.map((x) => x.budget)))

console.log('\n## 6. Tidskonstanter — glidningens tidskonstant (200 tegn/s, kontrol ellers)')
console.log('tau(s)'.padStart(7) + ['100', '500', '900'].map((x) => `gain@${x}ms`.padStart(11)).join('') + ['100', '500', '900'].map((x) => `lag@${x}`.padStart(9)).join('') + '  overshoot  settling  teori|H|@500ms')
for (const [tau, rad] of Object.entries(d.tidskonstanter.glidning)) console.log(f(Number(tau), 3).padStart(7) + [100, 500, 900].map((p) => f(rad.pakker[p].gain).padStart(11)).join('') + [100, 500, 900].map((p) => f(rad.pakker[p].lagMiddel, 0).padStart(9)).join('') + `  ${f(rad.trin.overshootMax).padStart(9)}  ${f(rad.trin.settlingMax, 0).padStart(8)}  ${f(rad.teoriDaempning[500], 3).padStart(10)}`)
console.log('\nKildeestimatets vindue (halvering 0,1 s):')
for (const [n, rad] of Object.entries(d.tidskonstanter.vindue).filter(([n]) => n.endsWith('0.1 s'))) console.log(n.padEnd(34) + [100, 500, 900].map((p) => `gain ${f(rad.pakker[p].gain)}`.padStart(12)).join('') + '   overshoot ' + f(rad.trin.overshootMax))

// ── 7. Shortlist pr. plan (til visuel afprøvning i pacer-lab) ──
const SHORT = ['K', 'SP06-f06', 'SP06+G06', 'SP10+R1+G06', 'SP03-t05-f06', 'M4+R2+G06']
console.log('\n## 7. Shortlist pr. plan: cv50 / accP95 / maxDec / lagP95 / afløbMax / hug% (K og Chat til sammenligning)')
for (const p of P) {
  console.log('\n' + p)
  const rad = (navn, m) => console.log('  ' + navn.padEnd(14) + [m.cv50, m.accP95, m.maxDec, m.lagP95, m.afloebMax, f((m.burstAndel ?? NaN) * 100, 0)].map((x) => String(x ?? '–').padStart(8)).join(''))
  console.log('  ' + ''.padEnd(14) + ['cv50', 'accP95', 'maxDec', 'lagP95', 'afløb', 'hug%'].map((x) => x.padStart(8)).join(''))
  rad('Chat', chat[p])
  for (const c of SHORT) rad(c, d.resultat[c][p])
}
