/**
 * Kandidat-forsøget: tre hypoteser (setpoint, henfaldende hukommelse, selvstændig opstartsrampe) og
 * tidskonstanter, afprøvet individuelt og i kombination mod Soft-pacerens ur som KONTROL.
 *
 *   SRC_LIB=<Soft-træets src/lib> npx vite-node src/harness/pacer-isolation/kandidater.sim.mjs <ud.json>
 *
 * Ingen produktionskode ændres. Kontrollen er den ægte `advanceCodePace`; kandidat-motoren (`candidates.mjs`)
 * er en kopi, og et fidelitetstjek skal give 0 afvigelser før noget måles.
 */
import { writeFileSync } from 'node:fs'
import * as S from './schedules.mjs'
import { simulate, KONTROL, KATALOG, GLID_TAU_PRODUKTION } from './candidates.mjs'
import { maal, dynamik, responsivitet, stepRespons, genopretning, burstAndel, mean, r } from './metrics.mjs'

const LIB = process.env.SRC_LIB
if (!LIB) { console.error('SRC_LIB mangler'); process.exit(2) }
const orig = await import(`${LIB}/codePaceClock.ts`)

// ── fidelitet: KONTROL-motoren skal ligne originalen bit for bit ──
function koerOrig(plan, phase) {
  const frameMs = 1000 / 60
  const arr = [...plan].sort((a, b) => a[0] - b[0])
  let target = 0, shown = 0, active = false, ai = 0, clock = orig.startCodePace()
  const serie = []
  const tEnd = arr.at(-1)[0] + 15000
  for (let k = 0; ; k++) {
    const tf = phase + k * frameMs
    if (tf > tEnd) break
    while (ai < arr.length && arr[ai][0] <= tf) { target += arr[ai][1]; if (!active && shown < target) { active = true; clock.lastFrame = arr[ai][0] } ai++ }
    if (active) { const o = orig.advanceCodePace(clock, tf, target, shown); clock = o.clock; shown += o.step; if (shown >= target) active = false }
    serie.push(shown)
    if (ai >= arr.length && shown >= target && tf > arr.at(-1)[0] + 1000) break
  }
  return serie
}
const fPlaner = []
for (let i = 0; i < 20; i++) fPlaner.push(S.jitter(60 + i * 25, 12000, 100 + i))
for (const cps of [30, 80, 150, 300, 600]) for (const pak of [60, 250, 500, 900]) fPlaner.push(S.steady(cps, pak, 8000))
for (const b of [50, 400, 2000, 6000]) fPlaner.push(S.dump(b), S.impuls(b, 90, 200, 8000))
for (const v of Object.values(S.KANDIDAT_PLANER)) fPlaner.push(v.plan)
let fFrames = 0, fAfv = 0
for (const plan of fPlaner) for (const phase of [0, 5.3]) {
  const a = koerOrig(plan, phase), b = simulate(plan, KATALOG.K, { phase }).serie.map((p) => p.shown)
  if (a.length !== b.length) { fAfv++; continue }
  for (let i = 0; i < a.length; i++) { fFrames++; if (a[i] !== b[i]) fAfv++ }
}
console.log(`FIDELITET kontrol-motor vs original: ${fPlaner.length * 2} kørsler, ${fFrames} frames, ${fAfv} afvigelser`)
if (fAfv) { console.error('Motoren er ikke trofast — afbryder.'); process.exit(1) }

// ── Del 1: katalog × planer ──
const ud = { meta: { lib: LIB, glidTauProduktion: GLID_TAU_PRODUKTION, fidelitet: { kørsler: fPlaner.length * 2, frames: fFrames, afvigelser: fAfv } }, katalog: Object.keys(KATALOG), resultat: {}, tidskonstanter: {} }
function maalPlan(def, serie) {
  const plan = def.plan
  const m = maal(plan, serie)
  const o = { ...m, ...dynamik(serie, plan), ...responsivitet(serie, plan), burstAndel: burstAndel(serie, plan) }
  const tSlut = plan.at(-1)[0]
  if (def.trin) {
    const st = stepRespons(serie, def.trin, tSlut)
    o.step = st
    o.overshootMax = Math.max(0, ...st.map((x) => x.overshoot ?? 0))
    o.settlingMax = st.some((x) => x.settling === null) ? null : Math.max(...st.map((x) => x.settling))
    o.stigetidMed = r(mean(st.map((x) => x.stigetid50 ?? NaN).filter(Number.isFinite)), 0)
  }
  if (def.impulser) {
    const g = def.impulser.map(([t], i) => genopretning(serie, t, def.cps, def.impulser[i + 1]?.[0] ?? tSlut))
    o.genopretning = g
    o.genopretningMax = g.some((x) => x === null) ? null : Math.max(...g)
    o.genopretningUnstabil = g.filter((x) => x === null).length
  }
  return o
}
for (const [navn, cfg] of Object.entries(KATALOG)) {
  ud.resultat[navn] = {}
  for (const [pn, def] of Object.entries(S.KANDIDAT_PLANER)) ud.resultat[navn][pn] = maalPlan(def, simulate(def.plan, cfg).serie)
}
// Kontrakt fra paceRate.ts: 100 tegn skal stadig rulle roligt (> 1,9 s). Også 400 tegn som kontekst.
ud.kontrakt = {}
for (const [navn, cfg] of Object.entries(KATALOG)) {
  const tid = (n) => { const sr = simulate(S.dump(n), cfg, { tailMs: 30000 }).serie; return sr.find((p) => p.shown >= n)?.t ?? null }
  ud.kontrakt[navn] = { dump100: tid(100), dump400: tid(400) }
}
console.log('katalog færdig:', Object.keys(KATALOG).length, 'konfigurationer ×', Object.keys(S.KANDIDAT_PLANER).length, 'planer')

// ── Del 2: tidskonstantens betydning for filtreringen af pakkevariationer ──
const taus = [0.065, GLID_TAU_PRODUKTION, 0.25, 0.5, 1, 2]
const pakker = [100, 250, 500, 900]
const trapper = S.KANDIDAT_PLANER['skiftende kildetempo: trapper 100→300→100→500→100']
ud.tidskonstanter.glidning = {}
for (const tau of taus) {
  const cfg = { ...KONTROL, glideTau: tau === GLID_TAU_PRODUKTION ? null : tau }
  const rad = { tau, pakker: {} }
  for (const pak of pakker) {
    const plan = S.steady(200, pak, 20000)
    const m = maal(plan, simulate(plan, cfg).serie)
    rad.pakker[pak] = { gain: m.gain, cv50: m.cv50, cvUd: m.cvUd, lagMiddel: m.lagMiddel, lagP95: m.lagP95 }
  }
  rad.trin = maalPlan(trapper, simulate(trapper.plan, cfg).serie)
  rad.trin = { overshootMax: rad.trin.overshootMax, settlingMax: rad.trin.settlingMax, stigetidMed: rad.trin.stigetidMed }
  // første ordens lavpas: dæmpning af pakkefrekvensen f = 1/pak
  rad.teoriDaempning = Object.fromEntries(pakker.map((pak) => [pak, r(1 / Math.sqrt(1 + (2 * Math.PI * (1000 / pak) * tau) ** 2), 3)]))
  ud.tidskonstanter.glidning[tau] = rad
}
ud.tidskonstanter.vindue = {}
for (const w of [0.3, 0.6, 1.0]) for (const half of [0.1, 0.5]) {
  const cfg = { ...KONTROL, windowS: w, sourceHalf: half }
  const rad = { pakker: {} }
  for (const pak of pakker) { const plan = S.steady(200, pak, 20000); const m = maal(plan, simulate(plan, cfg).serie); rad.pakker[pak] = { gain: m.gain, cv50: m.cv50, lagMiddel: m.lagMiddel } }
  const t = maalPlan(trapper, simulate(trapper.plan, cfg).serie)
  rad.trin = { overshootMax: t.overshootMax, settlingMax: t.settlingMax, stigetidMed: t.stigetidMed }
  ud.tidskonstanter.vindue[`vindue ${w} s, halvering ${half} s`] = rad
}
writeFileSync(process.argv[2] ?? 'kandidater.json', JSON.stringify(ud))
console.log('skrevet', process.argv[2])
