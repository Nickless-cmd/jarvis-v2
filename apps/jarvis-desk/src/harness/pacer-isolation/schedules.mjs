/**
 * Leveringsplaner: hvornår og hvor mange tegn serveren leverer. Deterministiske (fast seed).
 * En plan er en liste af [tMs, tegn]. Alle planer er data, ikke adfærd — samme plan køres gennem
 * hver pacer, så forskellene skyldes pacerne og ikke inputtet.
 */
let seed = 1
const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }
const nulstil = (s) => { seed = s }

/** Jævn strøm: `cps` tegn/s leveret som pakker hver `pakMs`. */
export function steady(cps, pakMs, durMs, startMs = 0) {
  const ud = []
  const n = Math.round((cps * pakMs) / 1000)
  for (let t = startMs; t < startMs + durMs; t += pakMs) ud.push([t, n])
  return ud
}

/** Uregelmæssig levering: intervaller U(100, 900) ms, pakkestørrelse ∝ interval, ±50 %. */
export function jitter(meanCps, durMs, s = 7) {
  nulstil(s)
  const ud = []
  let t = 0
  while (t < durMs) {
    const dt = 100 + rnd() * 800
    ud.push([Math.round(t), Math.max(1, Math.round((dt * meanCps) / 1000 * (0.5 + rnd())))])
    t += dt
  }
  return ud
}

/** Ét stort dump. */
export const dump = (n, t = 0) => [[t, n]]

/** Rate-trin: liste af [cps, varighedMs], leveret i 250 ms-pakker. */
export function trin(liste, pakMs = 250) {
  const ud = []
  let t = 0
  for (const [cps, dur] of liste) { ud.push(...steady(cps, pakMs, dur, t)); t += dur }
  return ud
}

/** Impuls efterfulgt af jævn strøm: `B` tegn ved t=0, så `cps` i `pakMs`-pakker. */
export function impuls(B, cps, pakMs, durMs) {
  return [[0, B], ...steady(cps, pakMs, durMs, pakMs)]
}

/** Hovedsættet til rytme-sammenligningen. */
export const RYTME = {
  'jævn 100 cps / 500 ms': steady(100, 500, 20000),
  'jævn 200 cps / 500 ms': steady(200, 500, 20000),
  'jævn 200 cps / 100 ms': steady(200, 100, 20000),
  'jævn 400 cps / 500 ms': steady(400, 500, 20000),
  'jævn 40 cps / 250 ms (under gulvet)': steady(40, 250, 20000),
  'uregelmæssig ~200 cps': jitter(200, 20000),
  'rate-trin 60→300→60 cps': trin([[60, 6000], [300, 6000], [60, 6000]]),
  'dump 1200': dump(1200),
}

/** Til hukommelses-forsøgene. */
export const IMPULS_STOERRELSER = [300, 600, 1200, 2400]
export const EFTERFOELGENDE_CPS = [30, 60, 120, 250, 400]
export const PAKKEGAB_MS = [100, 250, 400, 600]

/** Realistiske syntese-profiler (som i videoerne): hvordan ser tempoet ud gennem én syntese? */
export const PROFILER = {
  'syntese 140 tegn, 1 pakke': dump(140),
  'syntese 180 tegn, 2 pakker / 500 ms': [[0, 90], [500, 90]],
  'syntese 1000 tegn, 10 pakker / 500 ms': steady(200, 500, 5000),
  'syntese 1000 tegn, 50 pakker / 100 ms': steady(200, 100, 5000),
}

// ───────────────────────── Realistiske og krævende planer (kandidat-forsøg) ─────────────────────────
const TEGN_PR_ORD = 6.3

/** Stykvis lineær kildetempo: punkter [[tSek, cps], …], leveret i `pakMs`-pakker. */
export function drift(punkter, pakMs = 250) {
  const slut = punkter.at(-1)[0] * 1000
  const cpsVed = (tMs) => {
    const ts = tMs / 1000
    for (let i = 1; i < punkter.length; i++) {
      const [t0, c0] = punkter[i - 1], [t1, c1] = punkter[i]
      if (ts <= t1) return c0 + ((c1 - c0) * (ts - t0)) / (t1 - t0)
    }
    return punkter.at(-1)[1]
  }
  const ud = []
  for (let t = 0; t < slut; t += pakMs) ud.push([t, Math.max(1, Math.round((cpsVed(t) * pakMs) / 1000))])
  return ud
}

/** Jævn strøm med netværksstalls: i hvert stall samles pakkerne og leveres som ét hug til sidst. */
export function stalls(cps, pakMs, durMs, liste) {
  const ud = []
  const n = Math.round((cps * pakMs) / 1000)
  let ophobet = 0, ventTil = 0
  for (let t = 0; t < durMs; t += pakMs) {
    const stall = liste.find(([a, d]) => t >= a && t < a + d)
    if (stall) { ophobet += n; ventTil = stall[0] + stall[1]; continue }
    if (ophobet && t >= ventTil) { ud.push([t, n + ophobet]); ophobet = 0 } else ud.push([t, n])
  }
  return ud
}

/** Poisson-lignende levering: eksponentielle intervaller og pakkestørrelser. */
export function poisson(middelIntervalMs, middelStoerrelse, durMs, s = 11) {
  nulstil(s)
  const ud = []
  let t = 0
  while (t < durMs) {
    t += -Math.log(1 - rnd()) * middelIntervalMs
    ud.push([Math.round(t), Math.max(1, Math.round(-Math.log(1 - rnd()) * middelStoerrelse))])
  }
  return ud
}

/** Gentagne impulser oven på en jævn strøm. `impulser` = [[tMs, tegn], …]. */
export function gentagneImpulser(cps, pakMs, durMs, impulser) {
  return [...steady(cps, pakMs, durMs), ...impulser].sort((a, b) => a[0] - b[0])
}

/** Korte synteser adskilt af værktøjskald (løkken stopper imellem), derefter et slutsvar. */
export function korteSynteser() {
  const ud = []
  const syn = [[0, [140]], [4000, [90, 90]], [9500, [200]], [13000, [120]], [19000, [80, 80, 60]], [24000, [100]]]
  for (const [t0, pakker] of syn) pakker.forEach((n, i) => ud.push([t0 + i * 500, n]))
  for (let i = 0; i < 10; i++) ud.push([29000 + i * 500, 95])
  return ud
}

/** Kopi af `SCENARIER` i kontinuitet.kor.mjs (videoernes former). */
export const AGENTISKE = {
  kort: { runder: [
    { toolMs: 500, latencyMs: 8000, synOrd: 22, pakOrd: 22, pakMs: 500 },
    { toolMs: 5000, latencyMs: 3000, synOrd: 18, pakOrd: 18, pakMs: 500 },
    { toolMs: 700, latencyMs: 3000, synOrd: 25, pakOrd: 13, pakMs: 500 },
    { toolMs: 1200, latencyMs: 1500, synOrd: 20, pakOrd: 20, pakMs: 500 },
    { toolMs: 600, latencyMs: 2500, synOrd: 30, pakOrd: 15, pakMs: 500 }],
    finaleLatencyMs: 4000, finaleOrd: 140, pakOrd: 15, pakMs: 500 },
  lang: { runder: [
    { toolMs: 9000, latencyMs: 2000, synOrd: 120, pakOrd: 12, pakMs: 400 },
    { toolMs: 3000, latencyMs: 7000, synOrd: 150, pakOrd: 15, pakMs: 500 },
    { toolMs: 1000, latencyMs: 4000, synOrd: 90, pakOrd: 6, pakMs: 150 }],
    finaleLatencyMs: 5000, finaleOrd: 220, pakOrd: 15, pakMs: 500 },
}

/** Én agentisk tur som leveringsplan. `jitter` forskyder pakker ±30 % og klumper ca. hver sjette. */
export function agentisk(spec, jitter = false, s = 21) {
  nulstil(s)
  const ud = []
  let T = 600
  const lever = (ord, pakOrd, pakMs) => {
    const total = Math.round(ord * TEGN_PR_ORD), pak = Math.round(pakOrd * TEGN_PR_ORD)
    let sendt = 0, k = 0
    const liste = []
    while (sendt < total) {
      const n = Math.min(pak, total - sendt)
      let t = T + k * pakMs
      if (jitter) t += (rnd() - 0.5) * 0.6 * pakMs + (rnd() < 0.16 ? pakMs * (1 + rnd() * 2) : 0)
      liste.push([Math.max(T, Math.round(t)), n]); sendt += n; k++
    }
    liste.sort((a, b) => a[0] - b[0])
    // pakker der ender inden for 20 ms af hinanden slås sammen (TCP-klumpning)
    for (const [t, n] of liste) { const sidste = ud.at(-1); if (sidste && t - sidste[0] < 20) sidste[1] += n; else ud.push([t, n]) }
    T = (liste.at(-1)?.[0] ?? T) + 300 + rnd() * 700
  }
  for (const r of spec.runder) { T += r.toolMs + r.latencyMs; lever(r.synOrd, r.pakOrd, r.pakMs) }
  T += spec.finaleLatencyMs
  lever(spec.finaleOrd, spec.pakOrd, spec.pakMs)
  return ud
}

/** Planer til kandidat-forsøget. `trin` = kendte rate-skift (til overshoot/settling), `impulser` = kendte impulser. */
export const KANDIDAT_PLANER = {
  'korte synteser (1–3 pakker, pauser imellem)': { plan: korteSynteser() },
  'gentagne impulser oven på 90 tegn/s': {
    plan: gentagneImpulser(90, 250, 40000, [[5000, 600], [12000, 900], [19000, 600], [26000, 1200], [33000, 400]]),
    impulser: [[5000, 600], [12000, 900], [19000, 600], [26000, 1200], [33000, 400]], cps: 90 },
  'skiftende kildetempo: trapper 100→300→100→500→100': {
    plan: trin([[100, 5000], [300, 5000], [100, 5000], [500, 5000], [100, 5000]]),
    trin: [{ t: 5000, fra: 100, til: 300 }, { t: 10000, fra: 300, til: 100 }, { t: 15000, fra: 100, til: 500 }, { t: 20000, fra: 500, til: 100 }] },
  'skiftende kildetempo: glidende drift 60→400→80': { plan: drift([[0, 60], [15, 400], [30, 80]]) },
  'netværksjitter: uregelmæssig ~200 tegn/s': { plan: jitter(200, 25000, 7) },
  'netværksjitter: stalls og hug (200 tegn/s)': { plan: stalls(200, 100, 25000, [[4000, 1200], [9000, 1500], [14000, 900], [19000, 1800]]) },
  'netværksjitter: poisson (mean 250 ms, 50 tegn)': { plan: poisson(250, 50, 25000) },
  'agentisk tur, kort-form': { plan: agentisk(AGENTISKE.kort) },
  'agentisk tur, lang-form': { plan: agentisk(AGENTISKE.lang) },
  'agentisk tur, kort-form med jitter': { plan: agentisk(AGENTISKE.kort, true) },
  'agentisk tur, lang-form med jitter': { plan: agentisk(AGENTISKE.lang, true) },
}
