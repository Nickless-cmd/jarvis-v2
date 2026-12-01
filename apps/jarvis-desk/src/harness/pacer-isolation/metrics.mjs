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
 *  - forsinkelse(t) = ventetiden for det ældste endnu ikke viste tegn, kun mens noget venter.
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
const ved = (serie, t) => { let lo = 0, hi = serie.length - 1, v = 0; while (lo <= hi) { const mid = (lo + hi) >> 1; if (serie[mid].t <= t) { v = serie[mid].shown; lo = mid + 1 } else hi = mid - 1 } return v }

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
  // Ventetiden for det ÆLDSTE endnu ikke viste tegn, kun mens noget venter. (Tidligere blev også frames uden
  // noget at vise talt med, så pauser mellem synteser og pass-through-bursts gav falsk forsinkelse.)
  for (const p of serie) {
    if (p.shown <= 0 || p.shown >= total || p.t < t0) continue
    if (arr(p.t) <= p.shown) continue
    lag.push(p.t - leveretTid(kum, p.shown + 1))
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

// ───────────────────────── Udvidede metrikker (kandidat-forsøg) ─────────────────────────
const rateVed = (serie, a, b = 250) => ((ved(serie, a + b) - ved(serie, a)) * 1000) / b

/** Acceleration og deceleration (tegn/s²) mellem nabovinduer à 250 ms i kernen. */
export function dynamik(serie, plan) {
  const kum = levering(plan)
  const fra = kum[0][0] + 500, til = kum.at(-1)[0]
  const rate = []
  for (let a = fra; a + 250 <= til + 1; a += 250) rate.push(rateVed(serie, a))
  const acc = []
  for (let i = 1; i < rate.length; i++) acc.push(((rate[i] - rate[i - 1]) * 1000) / 250)
  return {
    accP95: r(pct(acc.map(Math.abs), 0.95), 0),
    maxAcc: r(Math.max(0, ...acc), 0), maxDec: r(Math.min(0, ...acc), 0),
  }
}

/** Leveringer der ligger mere end `gapMs` fra hinanden regnes som hver sin syntese. */
export function bursts(plan, gapMs = 1500) {
  const kum = levering(plan)
  const ud = []
  let forrigeKum = 0
  for (let i = 0; i < kum.length; i++) {
    const [t, s] = kum[i]
    const ny = !ud.length || t - ud.at(-1).slut > gapMs
    if (ny) ud.push({ start: t, slut: t, foer: forrigeKum, total: s })
    else { ud.at(-1).slut = t; ud.at(-1).total = s }
    forrigeKum = s
  }
  return ud
}

/** Respons pr. syntese: tid til første nye tegn og tid fra sidste levering til sidste tegn. */
export function responsivitet(serie, plan) {
  const b = bursts(plan)
  const forste = [], afloeb = []
  for (const x of b) {
    const tFoerste = serie.find((p) => p.shown > x.foer && p.t >= x.start)?.t
    const tSidste = serie.find((p) => p.shown >= x.total && p.t >= x.start)?.t
    if (tFoerste !== undefined) forste.push(tFoerste - x.start)
    if (tSidste !== undefined) afloeb.push(tSidste - x.slut)
  }
  return {
    synteser: b.length,
    foersteTegnMed: r(pct(forste, 0.5), 0), foersteTegnMax: r(Math.max(...forste), 0),
    afloebMed: r(mean(afloeb), 0), afloebMax: r(Math.max(...afloeb), 0),
  }
}

/** Overshoot, settling og stigetid for kendte rate-skift. */
export function stepRespons(serie, trin, tilMs) {
  const ud = []
  for (let k = 0; k < trin.length; k++) {
    const { t, fra, til } = trin[k]
    const slut = Math.min(tilMs, trin[k + 1]?.t ?? tilMs, t + 8000)
    const maal_ = Math.max(til, 48), foer = Math.max(fra, 48)
    const rs = []
    for (let a = t; a + 500 <= slut; a += 50) rs.push([a, rateVed(serie, a, 500)])
    const op = til > fra
    const ekstrem = op ? Math.max(...rs.map(([, v]) => v)) : Math.min(...rs.map(([, v]) => v))
    const bredde = Math.abs(maal_ - foer)
    const over = bredde > 10 ? (op ? (ekstrem - maal_) / bredde : (maal_ - ekstrem) / bredde) : null
    const halv = foer + 0.5 * (maal_ - foer)
    const t50 = rs.find(([, v]) => (op ? v >= halv : v <= halv))?.[0]
    let settling = null
    for (let i = 0; i < rs.length; i++) {
      const blok = rs.filter(([a]) => a >= rs[i][0] && a <= rs[i][0] + 1000)
      if (blok.length >= 18 && blok.every(([, v]) => Math.abs(v - maal_) <= 0.2 * maal_)) { settling = rs[i][0] - t; break }
    }
    ud.push({ retning: op ? 'op' : 'ned', overshoot: over === null ? null : r(Math.max(0, over)), stigetid50: t50 === undefined ? null : t50 - t, settling })
  }
  return ud
}

/** Tid fra en impuls til stabilt TEMPO: 2 s-vinduer med cv på 500 ms-bins ≤ 0,3 og middeltempo inden for ±25 % af kilden. (Pakke-synkron «rytme» måles separat som hug-andel.) */
export function genopretning(serie, tImp, cps, tNaeste) {
  const maal_ = Math.max(cps, 48)
  const ok = (a) => {
    const bins = []
    for (let x = a; x < a + 2000; x += 500) bins.push(ved(serie, x + 500) - ved(serie, x))
    const mu = mean(bins), s = sd(bins)
    const tempo = ((ved(serie, a + 2000) - ved(serie, a)) * 1000) / 2000
    return mu > 0 && s / mu <= 0.3 && Math.abs(tempo - maal_) <= 0.25 * maal_
  }
  const kandidater = []
  for (let a = tImp; a + 2000 <= tNaeste; a += 250) kandidater.push([a, ok(a)])
  for (let i = 0; i < kandidater.length; i++) if (kandidater.slice(i).every(([, g]) => g)) return kandidater[i][0] - tImp
  return null
}

/** Andel af 2 s-vinduer (i kernen efter 3 s) hvor fremvisningen er pakke-synkron: cv50 > 0,7. */
export function burstAndel(serie, plan) {
  const kum = levering(plan)
  const fra = kum[0][0] + 3000, til = kum.at(-1)[0]
  let n = 0, hug = 0
  for (let a = fra; a + 2000 <= til; a += 500) {
    const bins = []
    for (let x = a; x < a + 2000; x += 50) bins.push(ved(serie, x + 50) - ved(serie, x))
    const mu = mean(bins)
    if (mu <= 0) continue
    n++; if (sd(bins) / mu > 0.7) hug++
  }
  return n ? r(hug / n) : null
}
