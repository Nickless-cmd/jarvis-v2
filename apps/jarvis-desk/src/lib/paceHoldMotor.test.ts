import { describe, expect, it } from 'vitest'
import * as produktion from './paceHoldMotor.mjs'
import * as harness from '../harness/pacer-isolation/candidates.mjs'
import { LAB_SCENARIER } from '../harness/pacer-isolation/lab.mjs'

describe('produktionens H 80 %-motor er den godkendte (frosne) motor', () => {
  it('konfigurationen er præcis den godkendte', () => {
    expect(produktion.holdCfg(0.8)).toEqual({
      hold: { f: 0.8, sDef: 180, vindue: 4, minData: 0.9, tauUp: 2, tauDown: 8, smax: 350, lMax: 6, min: 30 },
      glideTau: 0.35, catchUp: 'off', retain: false,
    })
  })

  it.each(LAB_SCENARIER.map((s) => [s.navn, s.plan] as const))('giver identisk vist-tekst-serie som harnessens motor: %s', (_navn, plan) => {
    const a = produktion.simulate(plan, produktion.holdCfg(0.8), { tailMs: 40000 })
    const b = harness.simulate(plan, harness.holdCfg(0.8), { tailMs: 40000 })
    expect(a.serie).toEqual(b.serie)
    expect(a.serie.length).toBeGreaterThan(100)
  })
})
