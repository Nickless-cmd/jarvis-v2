/**
 * PRODUKTIONSKOPI af pacer-motoren for H (fastholdt tempo) ved 80 % — VERBATIM `harness/pacer-isolation/candidates.mjs` (commit 798bebb5f).
 * Ændres ikke: `lib/paceHoldMotor.test.ts` kræver at den giver PRÆCIS samme viste-tekst-serie som harnessens motor (de frosne golden-spor
 * i `docs/audits/data/2026-12-01-pacer-valgt/`). Konfiguration: `holdCfg(0.8)`.
 */
/**
 * Kandidat-motor for Soft-pacerens ur. Ren JS uden imports, så den kan køres i både Node og browseren
 * (pacer-lab). Det er en KOPI af `advanceCodePace` (codex/code-pacing-soft @ 5ec32ece8) med de
 * mekanismer der skal afprøves som flag. Ingen produktionskode ændres.
 *
 * Med `KONTROL` (alle kandidat-flag slået fra) skal den give bit-identisk samme resultat som originalen;
 * `kandidater.sim.mjs` tjekker det på 96 kørsler før noget andet måles, og afbryder ved én afvigelse.
 *
 * Tre hypoteser + tidskonstanter:
 *   setpoint — regulér mod en bufferdybde (sekunders tekst) i stedet for en ratchet:
 *              rate = s + (pe − L·s) / tauC,  s = max(gulv, kildeestimat),  nedre grænse pending / tMax
 *              pe = pending, eller (med filtTau) pending lavpasfiltreret så pakkesavtakken ikke bliver regulatorens fejl
 *   memory   — catch-up-hukommelsen henfalder kontinuerligt mod kildens aktuelle tempo (tidskonstant tauM),
 *              også over korte tømninger
 *   ramp     — selvstændig opstartsrampe: smoothstep over T sekunder efter en frisk start, evt. seedet fra
 *              forrige synteses tempo (seed = andel 0..1)
 *   glideTau — glidningens tidskonstant i sekunder (null = produktionens 0,12 pr. 60 Hz-frame ≈ 0,130 s)
 */
export const K = { GULV: 48, LOFT: 4000, VINDUE: 0.3, CATCH: 3, KILDE_EMA: 0.02, KILDE_HALVERING: 0.1, GLID: 0.12 }

export const KONTROL = {
  source: true, retain: true, catchUp: 'ratchet', glide: true,
  glideTau: null, windowS: K.VINDUE, idleS: K.VINDUE, sourceEma: K.KILDE_EMA, sourceHalf: K.KILDE_HALVERING, catchS: K.CATCH,
  setpoint: null, memory: null, ramp: null,
  // Hastighedsfaktor (1 = uændret). Skalerer KUN den rate der bliver til tegn; rytme og glidning beregnes som før.
  // fartRegulering 'afdaempet': bufferen (pending) regulatoren ser skaleres med fart, så den ikke trækker tempoet tilbage mod kilden.
  fart: 1, fartRegulering: 'uaendret',
  // Fastholdt tempo (hold): ét tempo fra første til sidste tegn, se holdCfg(). null = fra.
  hold: null,
}
/** Produktionens `glidningstid` i sekunder, til sammenligning med kandidaternes. */
export const GLID_TAU_PRODUKTION = -1 / (60 * Math.log(1 - K.GLID))

export function startClock() {
  return {
    lastFrame: null, windowStart: null, windowLength: 0, observedLength: 0, windowPackets: 0,
    lastArrivalTime: null, packetRate: 0, arrivalIntervals: 0, previousWindowHadGrowth: false,
    idleSince: null, sourceRate: 0, catchUpRate: 0, rate: K.GULV, credit: 0,
    rampStart: null, pendFilt: null, sHold: null, t0: 0, base: 0, hist: [],
  }
}

export function advance(cfgIn, previous, now, target, shown) {
  const cfg = { ...KONTROL, ...cfgIn }
  const clock = { ...previous }
  if (clock.idleSince !== null && target > shown) {
    const idle = (now - clock.idleSince) / 1000
    const settled = idle >= cfg.idleS
    const senesteTempo = clock.rate
    if (settled) {
      clock.rate = cfg.ramp && cfg.ramp.seed ? Math.max(K.GULV, cfg.ramp.seed * senesteTempo) : K.GULV
      clock.sourceRate = 0
      clock.windowStart = null
      clock.previousWindowHadGrowth = false
      clock.rampStart = null
      clock.pendFilt = null
    }
    if (cfg.memory) {
      const s = Math.max(K.GULV, clock.sourceRate)
      clock.catchUpRate = settled ? 0 : s + (senesteTempo - s) * Math.exp(-idle / cfg.memory.tauM)
    } else {
      clock.catchUpRate = cfg.retain ? (settled ? 0 : senesteTempo) : 0
    }
    clock.idleSince = null
  }
  const dt = clock.lastFrame === null ? 0 : Math.min(0.1, Math.max(0, (now - clock.lastFrame) / 1000))
  clock.lastFrame = now
  if (clock.windowStart === null) {
    if (cfg.hold) clock.rate = cfg.hold.f * (clock.sHold ?? cfg.hold.sDef) // start i tempo fra første tegn, ikke i gulvet
    if (cfg.hold) { clock.t0 = now; clock.base = shown; clock.hist = [[now, target]] } // base = tekst fra tidligere synteser (allerede vist)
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
    if (cfg.hold) { clock.hist.push([now, target]); while (clock.hist.length > 2 && clock.hist[1][0] < now - 12000) clock.hist.shift() }
  }
  clock.observedLength = target
  const windowSeconds = (now - clock.windowStart) / 1000
  if (windowSeconds >= cfg.windowS) {
    const growth = Math.max(0, target - clock.windowLength)
    if (growth > 0 && (clock.windowPackets > 1 || clock.previousWindowHadGrowth || clock.packetRate > 0)) {
      const measured = clock.windowPackets === 1 && clock.packetRate > 0
        ? clock.packetRate : growth / windowSeconds
      if (cfg.source) {
        clock.sourceRate = clock.sourceRate <= K.GULV ? measured
          : clock.sourceRate + (measured - clock.sourceRate) * cfg.sourceEma
      }
    } else {
      if (cfg.retain && !cfg.setpoint) clock.catchUpRate = Math.max(clock.catchUpRate, clock.rate)
      if (cfg.source) {
        clock.sourceRate = K.GULV + (clock.sourceRate - K.GULV) * Math.pow(0.5, windowSeconds / cfg.sourceHalf)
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
    clock.pendFilt = null
    clock.idleSince ??= now
    return { clock, step: 0 }
  }
  const s = Math.max(K.GULV, clock.sourceRate)
  const pend = cfg.fart !== 1 && cfg.fartRegulering === 'afdaempet' ? pending * cfg.fart : pending
  if (cfg.setpoint) {
    const { L, tauC, tMax, filtTau } = cfg.setpoint
    let pe = pend
    if (filtTau) {
      clock.pendFilt = clock.pendFilt == null ? pend : clock.pendFilt + (pend - clock.pendFilt) * (1 - Math.exp(-dt / filtTau))
      pe = clock.pendFilt
    }
    clock.catchUpRate = Math.max(s + (pe - L * s) / tauC, pend / (tMax ?? cfg.catchS))
  } else if (cfg.memory) {
    clock.catchUpRate = Math.max(pend / cfg.catchS, s + (clock.catchUpRate - s) * Math.exp(-dt / cfg.memory.tauM))
  } else if (cfg.catchUp === 'ratchet') clock.catchUpRate = Math.max(clock.catchUpRate, pend / cfg.catchS)
  else if (cfg.catchUp === 'memoryless') clock.catchUpRate = pend / cfg.catchS
  else clock.catchUpRate = 0
  let desired = Math.min(K.LOFT, Math.max(K.GULV, clock.sourceRate, clock.catchUpRate))
  if (cfg.ramp) {
    clock.rampStart ??= now
    const t = (now - clock.rampStart) / 1000
    if (t < cfg.ramp.T) {
      const x = t / cfg.ramp.T
      desired = K.GULV + (desired - K.GULV) * x * x * (3 - 2 * x)
    }
  }
  if (cfg.hold) {
    const h = cfg.hold
    // KILDETEMPO = gennemsnitlig ankomst over de seneste `vindue` sekunder (ikke pakke-for-pakke), så en hakkende levering
    // ikke undervurderes eller overvurderes. Først når der er data nok (minData); før det bruges `sDef`.
    // Målt MELLEM ankomster (første ankomst i vinduet → seneste ankomst), så pakkernes diskrete spring ikke giver et skævt tal.
    const hist = clock.hist
    const grænse = now - h.vindue * 1000
    let i0 = 0
    for (let i = 0; i < hist.length; i++) { if (hist[i][0] < grænse) i0 = i; else break }
    const [t0h, c0h] = hist[i0]
    const [t1h] = hist.at(-1)
    const spand = (t1h - t0h) / 1000
    if (hist.length >= 2 && spand >= h.minData) {
      const m = Math.min((target - c0h) / spand, h.smax)
      // Låsning: stiger blødt (og højst 50 % over det låste pr. skridt), falder kun meget langsomt, og værdier under
      // 60 % af det låste ignoreres — så leveringens afslutning og et enkelt hug aldrig skifter tempoet.
      if (m <= 0) { /* intet målt endnu */ }
      else if (clock.sHold === null) clock.sHold = m
      else if (m > clock.sHold) clock.sHold += (Math.min(m, Math.max(1.5 * clock.sHold, 40)) - clock.sHold) * (1 - Math.exp(-dt / h.tauUp))
      else if (m > 0.6 * clock.sHold) clock.sHold += (m - clock.sHold) * (1 - Math.exp(-dt / h.tauDown))
    }
    // Tempo = f × låst kildetempo. Eneste buffer-led: en blød forsinkelsesgrænse pending / lMax, der først bliver bindende
    // når køen overstiger lMax sekunders tekst. Ingen catch-up under den.
    desired = Math.min(K.LOFT, Math.max(h.min, h.f * (clock.sHold ?? h.sDef), pending / h.lMax))
  }
  if (cfg.glide) {
    const blend = cfg.glideTau ? 1 - Math.exp(-dt / cfg.glideTau) : 1 - Math.pow(1 - K.GLID, dt * 60)
    clock.rate *= Math.exp(Math.log(desired / clock.rate) * blend)
  } else clock.rate = desired
  clock.credit += clock.rate * cfg.fart * dt
  const step = Math.min(pending, Math.floor(clock.credit + 1e-9))
  clock.credit -= step
  if (step === pending) { clock.credit = 0; clock.lastFrame = null; clock.idleSince = now }
  return { clock, step }
}

/** Simulér hookens løkke: samme som `usePacedBlocks` — hver frame advance, løkken stopper når alt er vist. */
export function simulate(plan, cfg, opt = {}) {
  const frameMs = 1000 / (opt.hz ?? 60), phase = opt.phase ?? 0
  const arr = [...plan].sort((a, b) => a[0] - b[0])
  const tEnd = arr.at(-1)[0] + (opt.tailMs ?? 15000)
  let target = 0, shown = 0, active = false, ai = 0, clock = startClock()
  const serie = [], spor = []
  for (let k = 0; ; k++) {
    const tf = phase + k * frameMs
    if (tf > tEnd) break
    while (ai < arr.length && arr[ai][0] <= tf) {
      target += arr[ai][1]
      if (!active && shown < target) { active = true; clock.lastFrame = arr[ai][0] }
      ai++
    }
    if (active) {
      const o = advance(cfg, clock, tf, target, shown)
      clock = o.clock; shown += o.step
      if (shown >= target) active = false
    }
    serie.push({ t: Math.round(tf * 10) / 10, shown })
    if (opt.spor) spor.push({ t: Math.round(tf), rate: clock.rate, catchUp: clock.catchUpRate, source: clock.sourceRate, pending: target - shown })
    if (ai >= arr.length && shown >= target && tf > arr.at(-1)[0] + 1000) break
  }
  return { serie, spor }
}

// ───────────────────────── Kandidat-katalog ─────────────────────────
const L = {
  K: null,
  M05: { memory: { tauM: 0.5 } }, M1: { memory: { tauM: 1 } }, M2: { memory: { tauM: 2 } }, M4: { memory: { tauM: 4 } },
  SP03: { setpoint: { L: 0.3, tauC: 1 } }, SP06: { setpoint: { L: 0.6, tauC: 1 } }, SP10: { setpoint: { L: 1.0, tauC: 1 } },
  'SP06-t05': { setpoint: { L: 0.6, tauC: 0.5 } }, 'SP06-t2': { setpoint: { L: 0.6, tauC: 2 } },
  'SP06-f03': { setpoint: { L: 0.6, tauC: 1, filtTau: 0.3 } }, 'SP06-f06': { setpoint: { L: 0.6, tauC: 1, filtTau: 0.6 } },
  'SP06-t05-f06': { setpoint: { L: 0.6, tauC: 0.5, filtTau: 0.6 } }, 'SP03-t05-f06': { setpoint: { L: 0.3, tauC: 0.5, filtTau: 0.6 } },
}
const RAMPER = { '': null, R1: { T: 1 }, R2: { T: 2 }, 'R1s': { T: 1, seed: 0.7 } }
const GLIDE = { '': null, G03: 0.3, G06: 0.6 }

export const KATALOG = {}
for (const [ln, lv] of Object.entries(L)) for (const [rn, rv] of Object.entries(RAMPER)) for (const [gn, gv] of Object.entries(GLIDE)) {
  const navn = [ln, rn, gn].filter(Boolean).join('+')
  KATALOG[navn] = { ...(lv ?? {}), ...(rv ? { ramp: rv } : {}), ...(gv ? { glideTau: gv } : {}) }
}

/** Fastholdt tempo. `f` = hastighedsfaktor; `sDef` = antaget kildetempo før det er målt (tegn/s); `lMax` = blød forsinkelsesgrænse (s). */
export function holdCfg(f, opt = {}) {
  return { hold: { f, sDef: 180, vindue: 4, minData: 0.9, tauUp: 2, tauDown: 8, smax: 350, lMax: 6, min: 30, ...opt }, glideTau: opt.glideTau ?? 0.35, catchUp: 'off', retain: false }
}
