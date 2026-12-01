/**
 * Metrikker for en pacers fremvisning. Input: leveringsplan og en tidsserie `serie` = liste af
 * { t, shown } pr. frame/tick (t i ms). Ingen pacer-specifik viden — samme lineal for alle.
 *
 * Definitioner (alle i tegn og ms):
 *  - ind-rate / ud-rate: tegn pr. sekund i ikke-overlappende 250 ms-vinduer.
 *  - KERNE: fra første levering + 500 ms til sidste levering. Her måles variationen; slutafløbet
 *    (efter sidste levering) er en del af forsinkelsen, ikke af rytmen.
 *  - CV = standardafvigelse / middelværdi over kerne-vinduerne.
 *  - GAIN = CV_ud / CV_ind. Under 1 absorberer pacer en uregelmæssig levering; over 1 forstærker den.
 *  - forsinkelse(t) = t − tidspunktet hvor det tegn der vises nu blev leveret.
 */
const VINDUE = 250
const pct = (a, p) => { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))] }
const mean = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1)
const sd = (a) => { const m = mean(a); return Math.sqrt(a.reduce((s, v) => s + (v - m) ** 2, 0) / (a.length || 1)) }
const r = (n, d = 2) => Number.isFinite(n) ? Math.round(n * 10 ** d) / 10 ** d : null

export function levering(plan) {
  const kum = []
  let s = 0
  for (const [t, n] of [...plan].sort((a, b) => a[0] - b[0])) { s += n; kum.push([t, s]) }
  return kum
}
/** Tidspunktet hvor tegn nummer `i` (1-baseret) var leveret. */
const leveretTid = (kum, i) => { for (const [t, s] of kum) if (s >= i) return t; return kum.at(-1)[0] }

function vinduer(serie, fra, til, hent) {
  const ud = []
  for (let a = fra; a + VINDUE <= til; a += VINDUE) {
    const lo = hent(a), hi = hent(a + VINDUE)
    ud.push(((hi - lo) * 1000) / VINDUE)
  }
  return ud
}
const ved = (serie, t) => { let v = 0; for (const p of serie) { if (p.t <= t) v = p.shown; else break } return v }

export function maal(plan, serie) {
  const kum = levering(plan)
  const t0 = kum[0][0], tSlut = kum.at(-1)[0], total = kum.at(-1)[1]
  const arr = (t) => { let v = 0; for (const [tt, s] of kum) { if (tt <= t) v = s; else break } return v }
  const fra = t0 + 500
  const ind = vinduer(null, fra, tSlut + 1, arr)
  const ud = vinduer(serie, fra, tSlut + 1, (t) => ved(serie, t))
  const cvInd = sd(ind) / (mean(ind) || NaN)
  const cvUd = sd(ud) / (mean(ud) || NaN)
  // forsinkelse pr. frame mens der vises noget og noget venter
  const lag = []
  for (const p of serie) {
    if (p.shown <= 0 || p.shown >= total || p.t < t0) continue
    lag.push(p.t - leveretTid(kum, p.shown))
  }
  const sidsteVist = serie.find((p) => p.shown >= total)?.t ?? NaN
  // Finkornet rytme: 50 ms-bins. Fanger burst-karakter som 250 ms-vinduer skjuler.
  // stilstandMedBacklog = andel af bins uden fremgang mens noget venter (ikke «ingen frames»).
  const bins = []
  let stille = 0, medBacklog = 0
  for (let a = fra; a + 50 <= tSlut + 1; a += 50) {
    const s0 = ved(serie, a), s1 = ved(serie, a + 50)
    bins.push(s1 - s0)
    if (arr(a) > s0) { medBacklog++; if (s1 === s0) stille++ }
  }
  const cv50 = sd(bins) / (mean(bins) || NaN)
  // største ændring i ud-rate mellem to nabovinduer (acceleration)
  let maxSkift = 0
  for (let i = 1; i < ud.length; i++) maxSkift = Math.max(maxSkift, Math.abs(ud[i] - ud[i - 1]))
  return {
    kerneVinduer: ud.length,
    indMiddel: r(mean(ind), 0), udMiddel: r(mean(ud), 0),
    cvInd: r(cvInd), cvUd: r(cvUd), gain: r(cvUd / cvInd),
    tempoP5: r(pct(ud, 0.05), 0), tempoMedian: r(pct(ud, 0.5), 0), tempoP95: r(pct(ud, 0.95), 0), tempoMax: r(Math.max(...ud), 0),
    spidsFaktor: r(pct(ud, 0.95) / pct(ud, 0.5)),
    maxSkift: r(maxSkift, 0),
    cv50: r(cv50), stilstandMedBacklog: r(medBacklog ? stille / medBacklog : 0), maxIBin: Math.max(0, ...bins),
    lagMiddel: r(mean(lag), 0), lagP95: r(pct(lag, 0.95), 0), lagMax: r(Math.max(...lag), 0),
    afloebMs: r(sidsteVist - tSlut, 0),
  }
}

/** Tid fra impulsen til udrate (250 ms-vindue) igen ligger inden for ±20 % af `maal`. null = aldrig. */
export function indsvingning(serie, fraMs, maalCps, tilMs) {
  const tol = 0.2
  const lag = []
  for (let a = fraMs; a + VINDUE <= tilMs; a += VINDUE) lag.push([a, ((ved(serie, a + VINDUE) - ved(serie, a)) * 1000) / VINDUE])
  for (let i = 0; i < lag.length; i++) {
    // kræver at de næste 4 vinduer (1 s) også ligger inden for båndet
    const blok = lag.slice(i, i + 4)
    if (blok.length === 4 && blok.every(([, v]) => Math.abs(v - maalCps) <= tol * maalCps)) return lag[i][0] - fraMs
  }
  return null
}
export { vinduer as _vinduer, ved as _ved, pct, mean, sd, r }
