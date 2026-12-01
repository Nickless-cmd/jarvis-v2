/**
 * Hastighed adskilt fra regulering: D (SP10+R2+G06) og E (Soft original) ved 100 / 80 / 65 % hastighed, med regulatoren
 * uændret eller afdæmpet. Måler om en lavere hastighed holder, eller om backlog-reguleringen trækker den op igen, og om
 * rytmen bliver mere kontinuerlig (temposkift, hul, teksthug) — ikke hvor hurtigt teksten bliver færdig.
 *
 *   node src/harness/pacer-isolation/fart.sim.mjs <ud.json>
 *
 * Ingen produktionskode ændres. Motoren er candidates.mjs (bit-identisk med originalen ved fart = 1).
 */
import { writeFileSync } from 'node:fs'
import { simulate, KATALOG, holdCfg } from './candidates.mjs'
import { LAB_SCENARIER } from './lab.mjs'
import { levering, maal, dynamik, burstAndel, pct, mean, sd, r, _ved } from './metrics.mjs'

const PLANER = ['Korte agentiske synteser (som video 1)', 'Længere synteser (som video 2)', 'Afsluttende besvarelse, jævn (ca. 1400 tegn)',
  'Én kort syntese, så slutsvar', 'Netværksjitter: Poisson', 'Netværksjitter: uregelmæssig levering', 'Gentagne impulser oven på jævn strøm']
const VARIANTER = {
  'D (SP10+R2+G06)': (f, reg) => ({ ...KATALOG['SP10+R2+G06'], fart: f, fartRegulering: reg }),
  'E (Soft original)': (f, reg) => ({ ...KATALOG.K, fart: f, fartRegulering: reg }),
  'H (fastholdt tempo)': (f) => holdCfg(f),
}
const FARTER = [1, 0.8, 0.65]
const REG = ['uaendret', 'afdaempet']

function fartMaal(plan, serie) {
  const kum = levering(plan)
  const t0 = kum[0][0]
  const arr = (t) => { let v = 0; for (const [tt, s] of kum) { if (tt <= t) v = s; else break } return v }
  const total = kum.at(-1)[1]
  const tFoerste = serie.find((p) => p.shown > 0)?.t ?? t0
  const tSidste = serie.find((p) => p.shown >= total)?.t ?? serie.at(-1).t
  // aktive 250 ms-vinduer: der vises noget, eller der venter noget
  const rate = []
  for (let a = tFoerste; a + 250 <= tSidste; a += 250) {
    const s0 = _ved(serie, a), s1 = _ved(serie, a + 250)
    if (arr(a) > s0 || s1 > s0) rate.push(((s1 - s0) * 1000) / 250)
  }
  const mu = mean(rate)
  const skift = []
  for (let i = 1; i < rate.length; i++) skift.push(Math.abs(rate[i] - rate[i - 1]))
  // længste periode uden fremgang mens noget venter
  let hul = 0, run = 0
  for (let i = 1; i < serie.length; i++) {
    const p = serie[i], q = serie[i - 1]
    if (arr(p.t) > p.shown && p.shown === q.shown) { run += p.t - q.t; hul = Math.max(hul, run) } else run = 0
  }
  const t80 = serie.find((p) => p.shown >= 0.8 * total)?.t ?? tSidste
  const hale = (0.2 * total * 1000) / Math.max(1, tSidste - t80)
  const forste = (0.8 * total * 1000) / Math.max(1, t80 - tFoerste)
  const vedHast = (a, b) => ((_ved(serie, b) - _ved(serie, a)) * 1000) / (b - a)
  const start = tSidste - tFoerste > 7000 ? vedHast(tFoerste + 300, tFoerste + 1500) / vedHast(tFoerste + 3000, tFoerste + 6000) : NaN
  const m = maal(plan, serie)
  return {
    startRatio: r(start),
    fart: r(mu, 0), fartMed: r(pct(rate, 0.5), 0), cvAktiv: r(sd(rate) / mu), temposkiftP95: r(pct(skift, 0.95), 0),
    spidsFaktor: r(pct(rate, 0.95) / pct(rate, 0.5)), laengsteHulMs: Math.round(hul), maxIBin50: m.maxIBin, hugAndel: burstAndel(serie, plan),
    cv50: m.cv50, lagMiddel: m.lagMiddel, lagP95: m.lagP95, lagMax: m.lagMax, visningsTidMs: Math.round(tSidste - tFoerste),
    haleRatio: r(hale / forste), accP95: dynamik(serie, plan).accP95,
  }
}

const ud = { meta: { planer: PLANER, farter: FARTER, regulering: REG }, resultat: {} }
for (const [vn, base] of Object.entries(VARIANTER)) {
  ud.resultat[vn] = {}
  for (const f of FARTER) for (const reg of (f === 1 || vn.startsWith('H') ? ['uaendret'] : REG)) {
    const navn = `${f * 100} % ${f === 1 ? '' : reg}`.trim()
    ud.resultat[vn][navn] = {}
    for (const pn of PLANER) {
      const plan = LAB_SCENARIER.find((s) => s.navn === pn).plan
      ud.resultat[vn][navn][pn] = fartMaal(plan, simulate(plan, base(f, reg), { tailMs: 40000 }).serie)
    }
  }
}
writeFileSync(process.argv[2] ?? 'fart.json', JSON.stringify(ud))

// ── tabeller ──
const f0 = (x, n = 0) => (x === null || x === undefined || !Number.isFinite(x) ? '–' : String(Math.round(x * 10 ** n) / 10 ** n))
for (const pn of PLANER) {
  console.log('\n## ' + pn)
  console.log('variant / hastighed'.padEnd(34) + ['tegn/s', 'ift.100%', 'κ', 'cv', 'skiftP95', 'hul ms', 'bin50', 'hug%', 'lagP95', 'lagMax', 'visning s', 'hale×', 'start/midte'].map((x) => x.padStart(9)).join(''))
  for (const [vn, rs] of Object.entries(ud.resultat)) {
    const ref = rs['100 %'][pn].fart
    for (const [navn, rr] of Object.entries(rs)) {
      const m = rr[pn]
      const f = parseFloat(navn) / 100
      const ratio = m.fart / ref
      console.log((vn.slice(0, 1) + ' ' + navn).padEnd(34) + [f0(m.fart), f0(ratio * 100) + '%', f0(ratio / f, 2), f0(m.cvAktiv, 2), f0(m.temposkiftP95), f0(m.laengsteHulMs), f0(m.maxIBin50), f0((m.hugAndel ?? NaN) * 100), f0(m.lagP95), f0(m.lagMax), f0(m.visningsTidMs / 1000, 1), f0(m.haleRatio, 2), f0(m.startRatio, 2)].map((x) => String(x).padStart(9)).join(''))
    }
  }
}
