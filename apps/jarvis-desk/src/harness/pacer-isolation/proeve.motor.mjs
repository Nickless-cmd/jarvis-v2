/**
 * Er pacingen i Code Mode-prøven PRÆCIS motoren fra prøvepladsen — dvs. upåvirket af rundelinjer, efterladte runder, synteser og fold?
 * Genafspiller den optagede målstreng (mål pr. frame fra pace-telemetrien) gennem `advance(holdCfg(0.8), …)` med de optagede frame-tider
 * og sammenligner den simulerede viste længde med den målte i browseren. Små afvigelser er forventelige (to rAF-ure, 1–2 frames forskudt).
 *   node proeve.motor.mjs <data.json> [...]
 */
import { readFileSync } from 'node:fs'
import { advance, holdCfg, startClock } from './candidates.mjs'
for (const fil of process.argv.slice(2)) {
  const d = JSON.parse(readFileSync(fil))
  const pf = d.paceFrames
  if (d.pace !== 'h80') {
    console.log(fil.split('/').pop(), '— ikke h80, springes over')
    continue
  }
  const cfg = holdCfg(0.8)
  let clock = startClock(),
    shown = 0,
    aktiv = false,
    maxAfv = 0,
    sumAfv = 0,
    n = 0,
    afv = []
  for (const p of pf) {
    if (!aktiv && shown < p.target) {
      aktiv = true
      clock.lastFrame = p.t
    }
    if (aktiv) {
      const o = advance(cfg, clock, p.t, p.target, shown)
      clock = o.clock
      shown += o.step
      if (shown >= p.target) aktiv = false
    }
    const a = Math.abs(shown - p.shown)
    maxAfv = Math.max(maxAfv, a)
    sumAfv += a
    n++
    afv.push(a)
  }
  const sl = pf.at(-1)
  console.log(
    `${fil.split('/').pop().padEnd(18)} frames ${n} · maks. afvigelse ${maxAfv} tegn · gennemsnit ${(sumAfv / n).toFixed(2)} · slut simuleret ${shown} / målt ${sl.shown} af ${sl.target}`,
  )
}
