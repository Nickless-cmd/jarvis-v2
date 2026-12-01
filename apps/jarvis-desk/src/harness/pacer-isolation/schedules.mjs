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
