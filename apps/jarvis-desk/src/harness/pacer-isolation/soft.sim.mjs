/**
 * Isoleret undersøgelse af Soft-pacerens ur (`advanceCodePace`, codex/code-pacing-soft).
 *
 *   SRC_LIB=<sti til src/lib på Soft-træet> npx vite-node src/harness/pacer-isolation/soft.sim.mjs <ud.json>
 *
 * Funktionen er ren, så den simuleres eksakt: samme rAF-løkke som `usePacedBlocks` (hver frame
 * `advanceCodePace(clock, now, target, shown)`, `shown += step`, løkken stopper når alt er vist og
 * genstartes af næste levering med `lastFrame = performance.now()`). Ingen produktionskode er ændret.
 *
 * Mekanismerne adskilles ved at køre en KOPI af funktionen med flag. Kopien er kun en gyldig lineal
 * hvis den med produktionsindstillingerne giver bit-identisk samme resultat som originalen:
 * `fidelitet()` tjekker det på 60 planer og afbryder med exit 1 hvis ikke. (Et tidligere forsøg på at
 * genskabe pacerens regel i hånden målte sin egen fejl og ikke produktionen.)
 */
import { writeFileSync } from 'node:fs'
import * as S from './schedules.mjs'
import { maal, indsvingning, _vinduer, _ved, pct, mean, r } from './metrics.mjs'

const LIB = process.env.SRC_LIB
if (!LIB) { console.error('SRC_LIB mangler (sti til apps/jarvis-desk/src/lib på Soft-træet)'); process.exit(2) }
const { advanceCodePace, startCodePace } = await import(`${LIB}/codePaceClock.ts`)
const P = await import(`${LIB}/paceRate.ts`)
const { PACE_GULV, PACE_LOFT, PACE_ANKOMST_VINDUE_S, PACE_CATCH_UP_SECONDS, PACE_KILDE_EMA, PACE_KILDE_GLEMSEL_S, PACE_GLIDNING } = P

// ───────────────────────── Kopi med flag ─────────────────────────
/** cfg: { source: bool, catchUp: 'ratchet'|'off'|'memoryless'|'decay', tau: sek, retain: bool, glide: bool } */
export const PRODUKTION = { source: true, catchUp: 'ratchet', tau: 1, retain: true, glide: true }

export function advanceVariant(cfg, previous, now, target, shown) {
  const clock = { ...previous }
  if (clock.idleSince !== null && target > shown) {
    const settled = (now - clock.idleSince) / 1000 >= PACE_ANKOMST_VINDUE_S
    if (settled) {
      clock.rate = PACE_GULV
      clock.sourceRate = 0
      clock.windowStart = null
      clock.previousWindowHadGrowth = false
    }
    clock.catchUpRate = cfg.retain ? (settled ? 0 : clock.rate) : 0
    clock.idleSince = null
  }
  const dt = clock.lastFrame === null ? 0 : Math.min(0.1, Math.max(0, (now - clock.lastFrame) / 1000))
  clock.lastFrame = now
  if (clock.windowStart === null) {
    clock.windowStart = now
    clock.windowLength = target
    clock.observedLength = target
    clock.windowPackets = 0
    clock.lastArrivalTime = target > 0 ? now : null
    clock.packetRate = 0
    clock.arrivalIntervals = 0
  }
  if (target > clock.observedLength) {
    clock.windowPackets += 1
    const gap = clock.lastArrivalTime === null ? 0 : (now - clock.lastArrivalTime) / 1000
    clock.arrivalIntervals = gap > 0 && gap <= 1 ? clock.arrivalIntervals + 1 : 0
    clock.packetRate = clock.arrivalIntervals >= 2 ? (target - clock.observedLength) / gap : 0
    clock.lastArrivalTime = now
  }
  clock.observedLength = target
  const windowSeconds = (now - clock.windowStart) / 1000
  if (windowSeconds >= PACE_ANKOMST_VINDUE_S) {
    const growth = Math.max(0, target - clock.windowLength)
    if (growth > 0 && (clock.windowPackets > 1 || clock.previousWindowHadGrowth || clock.packetRate > 0)) {
      const measured = clock.windowPackets === 1 && clock.packetRate > 0
        ? clock.packetRate : growth / windowSeconds
      if (cfg.source) {
        clock.sourceRate = clock.sourceRate <= PACE_GULV ? measured
          : clock.sourceRate + (measured - clock.sourceRate) * PACE_KILDE_EMA
      }
    } else {
      if (cfg.retain) clock.catchUpRate = Math.max(clock.catchUpRate, clock.rate)
      if (cfg.source) {
        clock.sourceRate = PACE_GULV + (clock.sourceRate - PACE_GULV)
          * Math.pow(0.5, windowSeconds / PACE_KILDE_GLEMSEL_S)
      }
    }
    clock.previousWindowHadGrowth = growth > 0
    clock.windowPackets = 0
    clock.packetRate = 0
    clock.windowStart = now
    clock.windowLength = target
  }
  const pending = Math.max(0, target - shown)
  if (!pending) {
    clock.credit = 0
    clock.lastFrame = null
    clock.idleSince ??= now
    return { clock, step: 0 }
  }
  if (cfg.catchUp === 'ratchet') clock.catchUpRate = Math.max(clock.catchUpRate, pending / PACE_CATCH_UP_SECONDS)
  else if (cfg.catchUp === 'memoryless') clock.catchUpRate = pending / PACE_CATCH_UP_SECONDS
  else if (cfg.catchUp === 'decay') clock.catchUpRate = Math.max(pending / PACE_CATCH_UP_SECONDS, clock.catchUpRate * Math.exp(-dt / cfg.tau))
  else clock.catchUpRate = 0
  const desired = Math.min(PACE_LOFT, Math.max(PACE_GULV, clock.sourceRate, clock.catchUpRate))
  if (cfg.glide) {
    const blend = 1 - Math.pow(1 - PACE_GLIDNING, dt * 60)
    clock.rate *= Math.exp(Math.log(desired / clock.rate) * blend)
  } else clock.rate = desired
  clock.credit += clock.rate * dt
  const step = Math.min(pending, Math.floor(clock.credit + 1e-9))
  clock.credit -= step
  if (step === pending) { clock.credit = 0; clock.lastFrame = null; clock.idleSince = now }
  return { clock, step }
}

// ───────────────────────── Simulering (hookens løkke) ─────────────────────────
export function simulate(plan, advance, opt = {}) {
  const frameMs = 1000 / (opt.hz ?? 60), phase = opt.phase ?? 0
  const arr = [...plan].sort((a, b) => a[0] - b[0])
  const tEnd = arr.at(-1)[0] + (opt.tailMs ?? 15000)
  let target = 0, shown = 0, active = false, ai = 0, clock = startCodePace()
  const serie = [], spor = []
  for (let k = 0; ; k++) {
    const tf = phase + k * frameMs
    if (tf > tEnd) break
    while (ai < arr.length && arr[ai][0] <= tf) {
      target += arr[ai][1]
      // useEffect: starter rAF hvis løkken ikke kører, og sætter lastFrame = performance.now()
      if (!active && shown < target) { active = true; clock.lastFrame = arr[ai][0] }
      ai++
    }
    if (active) {
      const o = advance(clock, tf, target, shown)
      clock = o.clock; shown += o.step
      if (shown >= target) active = false
    }
    serie.push({ t: Math.round(tf * 10) / 10, shown })
    spor.push({ t: Math.round(tf), rate: clock.rate, catchUp: clock.catchUpRate, source: clock.sourceRate, pending: target - shown })
    if (ai >= arr.length && shown >= target && tf > arr.at(-1)[0] + 1000) break
  }
  return { serie, spor }
}
const ægte = (c, n, t, s) => advanceCodePace(c, n, t, s)
const variant = (cfg) => (c, n, t, s) => advanceVariant(cfg, c, n, t, s)

// ───────────────────────── Trofasthed ─────────────────────────
function fidelitet() {
  const planer = []
  for (let i = 0; i < 20; i++) planer.push(S.jitter(60 + i * 25, 12000, 100 + i))
  for (const cps of [30, 80, 150, 300, 600]) for (const pak of [60, 250, 500, 900]) planer.push(S.steady(cps, pak, 8000))
  for (const b of [50, 400, 2000, 6000]) planer.push(S.dump(b), S.impuls(b, 90, 200, 8000))
  let frames = 0, afvig = 0
  for (const plan of planer) {
    for (const phase of [0, 5.3]) {
      const a = simulate(plan, ægte, { phase }).serie
      const b = simulate(plan, variant(PRODUKTION), { phase }).serie
      if (a.length !== b.length) { afvig++; continue }
      for (let i = 0; i < a.length; i++) { frames++; if (a[i].shown !== b[i].shown) afvig++ }
    }
  }
  return { planer: planer.length * 2, frames, afvigelser: afvig }
}
const F = fidelitet()
console.log(`FIDELITET kopi(produktion) vs original: ${F.planer} kørsler, ${F.frames} frames, ${F.afvigelser} afvigelser`)
if (F.afvigelser) { console.error('Kopien er ikke trofast — resultaterne ville måle kopien, ikke produktionen. Afbryder.'); process.exit(1) }

// ───────────────────────── A: rytme med den RIGTIGE funktion ─────────────────────────
const ud = { meta: { lib: LIB, fidelitet: F, frameHz: 60 }, rytme: {}, ablation: {}, shapley: {}, hukommelse: [], profiler: {} }
for (const [navn, plan] of Object.entries(S.PROFILER)) ud.profiler[navn] = { plan, serie: simulate(plan, ægte, { tailMs: 8000 }).serie }
for (const [navn, plan] of Object.entries(S.RYTME)) {
  const { serie } = simulate(plan, ægte)
  ud.rytme[navn] = maal(plan, serie)
}

// ───────────────────────── B: ablation og Shapley over tre mekanismer ─────────────────────────
const SPILLERE = ['kilde', 'backlog', 'glidning']
const cfgFor = (m) => ({
  source: m.kilde,
  catchUp: m.backlog ? 'ratchet' : 'off',
  retain: m.backlog,
  glide: m.glidning, tau: 1,
})
const delmaengder = []
for (let b = 0; b < 8; b++) delmaengder.push({ kilde: !!(b & 1), backlog: !!(b & 2), glidning: !!(b & 4), b })
const noegle = (m) => SPILLERE.map((s) => (m[s] ? s[0] : '-')).join('')
const FAKT = (n) => (n <= 1 ? 1 : n * FAKT(n - 1))
const METRIKKER = ['cvUd', 'spidsFaktor', 'lagP95', 'afloebMs', 'maxSkift']
for (const [navn, plan] of Object.entries(S.RYTME)) {
  if (navn.startsWith('dump')) continue
  const res = {}
  for (const m of delmaengder) res[noegle(m)] = maal(plan, simulate(plan, variant(cfgFor(m))).serie)
  ud.ablation[navn] = res
  // Shapley: gennemsnitlig marginal bidrag over alle rækkefølger af de tre mekanismer
  const sh = {}
  for (const met of METRIKKER) {
    const v = (S_) => res[noegle(Object.fromEntries(SPILLERE.map((s) => [s, S_.includes(s)])))][met]
    sh[met] = {}
    for (const i of SPILLERE) {
      const andre = SPILLERE.filter((x) => x !== i)
      let sum = 0
      for (let mask = 0; mask < 4; mask++) {
        const T = andre.filter((_, j) => mask & (1 << j))
        sum += (FAKT(T.length) * FAKT(SPILLERE.length - T.length - 1) / FAKT(SPILLERE.length)) * (v([...T, i]) - v(T))
      }
      sh[met][i] = r(sum)
    }
    sh[met]._grundlinje = v([]); sh[met]._alle = v(SPILLERE)
  }
  ud.shapley[navn] = sh
}

// ───────────────────────── B2: opstartsrampen i én syntese ─────────────────────────
// Den observerede 2–3× variation ligger i opstart (gulv → ankomsttempo) og afløb, ikke i den stationære strøm.
// Her isoleres hvilken mekanisme der skaber rampen: tempo i 500 ms-bins, tid til 90 % af ankomsttempoet,
// og CV over HELE fremvisningen (inkl. ramperne).
ud.rampe = {}
const bins500 = (serie, t0, n) => Array.from({ length: n }, (_, i) => (_ved(serie, t0 + (i + 1) * 500) - _ved(serie, t0 + i * 500)) * 2)
for (const navn of ['syntese 1000 tegn, 10 pakker / 500 ms', 'syntese 1000 tegn, 50 pakker / 100 ms']) {
  const plan = S.PROFILER[navn]
  const ankomst = 200
  const res = {}
  for (const m of delmaengder) {
    const { serie } = simulate(plan, variant(cfgFor(m)), { tailMs: 30000 })
    const total = plan.reduce((s, [, n]) => s + n, 0)
    const slut = serie.find((p) => p.shown >= total)?.t ?? serie.at(-1).t
    const bins = bins500(serie, 0, Math.ceil(slut / 500))
    const t90 = (() => { for (let a = 0; a < slut; a += 50) if ((_ved(serie, a + 250) - _ved(serie, a)) * 4 >= 0.9 * ankomst) return a; return null })()
    const aktive = bins.filter((b) => b > 0)
    const mu = mean(aktive), sd_ = Math.sqrt(mean(aktive.map((b) => (b - mu) ** 2)))
    res[noegle(m)] = { bins, tid90Ms: t90, cvHel: r(sd_ / mu), slutMs: slut, foerste: bins[0], max: Math.max(...bins) }
  }
  ud.rampe[navn] = res
  const sh = {}
  for (const met of ['tid90Ms', 'cvHel', 'slutMs']) {
    const v = (S_) => res[noegle(Object.fromEntries(SPILLERE.map((s) => [s, S_.includes(s)])))][met] ?? 0
    sh[met] = {}
    for (const i of SPILLERE) {
      const andre = SPILLERE.filter((x) => x !== i)
      let sum = 0
      for (let mask = 0; mask < 4; mask++) {
        const T = andre.filter((_, j) => mask & (1 << j))
        sum += (FAKT(T.length) * FAKT(SPILLERE.length - T.length - 1) / FAKT(SPILLERE.length)) * (v([...T, i]) - v(T))
      }
      sh[met][i] = r(sum)
    }
    sh[met]._grundlinje = v([]); sh[met]._alle = v(SPILLERE)
  }
  ud.rampe[navn]._shapley = sh
}

// ───────────────────────── C: ratchet-hukommelse ─────────────────────────
const VARIANTER = {
  produktion: PRODUKTION,
  'ingen-bevarelse': { ...PRODUKTION, retain: false },
  'uden-hukommelse': { ...PRODUKTION, catchUp: 'memoryless', retain: false },
  'DIAGNOSTIK-henfald-1s': { ...PRODUKTION, catchUp: 'decay', tau: 1, retain: true },
}
const DUR = 40000
for (const B of S.IMPULS_STOERRELSER) for (const cps of S.EFTERFOELGENDE_CPS) for (const gab of S.PAKKEGAB_MS) {
  const plan = S.impuls(B, cps, gab, DUR)
  const mal = Math.max(cps, PACE_GULV)
  for (const [vn, cfg] of Object.entries(VARIANTER)) {
    const { serie, spor } = simulate(plan, vn === 'produktion' ? ægte : variant(cfg), { tailMs: 6000 })
    const tom = (t) => spor.find((p) => p.t >= t)
    // efter impulsen er tømt: hvor hurtigt viser den i forhold til hvad der kommer ind?
    const v = _vinduer(null, 10000, DUR, (t) => _ved(serie, t))
    ud.hukommelse.push({
      impuls: B, efterCps: cps, pakkegabMs: gab, variant: vn,
      indsvingningMs: indsvingning(serie, 0, mal, DUR),
      hale: (() => { const m = maal(plan.filter(([tt]) => tt >= 10000).map(([tt, n]) => [tt - 10000, n]), serie.filter((p) => p.t >= 10000).map((p) => ({ t: p.t - 10000, shown: p.shown - (serie.find((q) => q.t >= 10000)?.shown ?? 0) }))); return { cv50: m.cv50, stilstandMedBacklog: m.stilstandMedBacklog, maxIBin: m.maxIBin, gain: m.gain } })(),
      overskudsfaktor: r(pct(v, 0.5) / cps),
      tempoP95Efter10s: r(pct(v, 0.95), 0),
      catchUp: { t5: r(tom(5000)?.catchUp, 0), t10: r(tom(10000)?.catchUp, 0), t20: r(tom(20000)?.catchUp, 0), t40: r(tom(40000)?.catchUp, 0) },
      pending: { t10: tom(10000)?.pending, t20: tom(20000)?.pending },
      lagEfter10s: (() => {
        const kum = []; let s = 0
        for (const [t, n] of plan) { s += n; kum.push([t, s]) }
        const lag = []
        const arrVed = (tt) => { let v = 0; for (const [t2, k] of kum) { if (t2 <= tt) v = k; else break } return v }
        for (const p of serie) if (p.t >= 10000 && p.t <= DUR && p.shown > 0 && arrVed(p.t) > p.shown) {
          const ta = kum.find(([, k]) => k >= p.shown + 1)?.[0]
          if (ta !== undefined) lag.push(p.t - ta)
        }
        return { middel: r(mean(lag), 0), p95: r(pct(lag, 0.95), 0) }
      })(),
    })
  }
}

writeFileSync(process.argv[2] ?? 'soft.json', JSON.stringify(ud))
console.log('skrevet', process.argv[2], '· rytme', Object.keys(ud.rytme).length, '· ablation', Object.keys(ud.ablation).length, '· hukommelse', ud.hukommelse.length)
