import { describe, expect, it } from 'vitest'
import {
  hentRevision, medLokalState, nyesteRevision, opretHistorik, rulTilbage,
  sammenlignRevisioner, tilfoejRevision, type FladeHistorik, type FladeSpec, type RevisionsResultat,
} from './fladeRevisioner'

const v1: FladeSpec = { type: 'table', title: 'Drift', columns: ['navn'], rows: [['api']] }
const v2: FladeSpec = { type: 'table', title: 'Drift nu', columns: ['navn'], rows: [['api'], ['db']] }

function ok(r: RevisionsResultat): FladeHistorik {
  if (!r.ok) throw new Error(r.fejl.kode)
  return r.historik
}

const toRevisioner = () => ok(tilfoejRevision(opretHistorik('flade-1', v1, { valgt: 0 }, 100), 1, v2, 200))

describe('historik', () => {
  it('giver monotone revisioner med tidsstempel og årsag', () => {
    expect(toRevisioner().revisioner.map((r) => [r.revision, r.tidsstempel, r.aarsag]))
      .toEqual([[1, 100, 'oprettet'], [2, 200, 'redigeret']])
  })

  it('et snapshot kan ikke ændres — hverken udefra eller indefra', () => {
    const rows = [['api']]
    const h = opretHistorik('f', { type: 'table', rows })
    rows[0]![0] = 'ændret'
    expect(hentRevision(h, 1)!.spec.rows).toEqual([['api']])
    expect(() => { (h.revisioner[0]!.spec.rows as string[][])[0]![0] = 'x' }).toThrow(TypeError)
  })

  it('afviser indhold der ikke er rene data', () => {
    const med = (x: unknown) => () => opretHistorik('f', { type: 'table', x } as unknown as FladeSpec)
    expect(med(() => 1)).toThrow(TypeError)
    expect(med(Number.NaN)).toThrow(TypeError)
    expect(med(new Date())).toThrow(TypeError)
  })

  it('stale base: en revision der ikke findes giver typet fejl', () => {
    const h = toRevisioner()
    expect(tilfoejRevision(h, 7, v1)).toEqual({ ok: false, fejl: { kode: 'ukendt_revision', revision: 7, nyeste: 2 } })
    expect(h.revisioner).toHaveLength(2)
  })

  it('stale base: en overhalet revision afvises også', () => {
    expect(tilfoejRevision(toRevisioner(), 1, v1))
      .toEqual({ ok: false, fejl: { kode: 'foraeldet_basis', revision: 1, nyeste: 2 } })
  })

  it('rollback er fremadrettet: ny revision, historikken urørt', () => {
    const foer = toRevisioner()
    const efter = ok(rulTilbage(foer, 1, 300))
    expect(efter.revisioner.slice(0, 2)).toEqual(foer.revisioner)
    expect(foer.revisioner).toHaveLength(2)
    expect(nyesteRevision(efter)).toEqual({ revision: 3, tidsstempel: 300, aarsag: 'rollback', spec: v1 })
  })

  it('rollback til ukendt revision afvises', () => {
    expect(rulTilbage(toRevisioner(), 9)).toMatchObject({ ok: false, fejl: { kode: 'ukendt_revision' } })
  })

  it('identitet og lokal state overlever redigering og rollback', () => {
    const h = ok(rulTilbage(medLokalState(toRevisioner(), { valgt: 3 }), 1))
    expect(h.fladeId).toBe('flade-1')
    expect(h.lokalState).toEqual({ valgt: 3 })
  })
})

describe('sammenlignRevisioner', () => {
  it('finder tilføjede, fjernede og ændrede felter med sti', () => {
    const h = opretHistorik('f', { type: 'table', title: 'a', gammel: true, rows: [['x']] })
    const h2 = ok(tilfoejRevision(h, 1, { type: 'table', title: 'b', ny: 1, rows: [['x'], ['y']] }))
    expect(sammenlignRevisioner(h2.revisioner[0]!, h2.revisioner[1]!)).toEqual({
      tilfoejet: [{ sti: ['rows', 1], vaerdi: ['y'] }, { sti: ['ny'], vaerdi: 1 }],
      fjernet: [{ sti: ['gammel'], vaerdi: true }],
      aendret: [{ sti: ['title'], fra: 'a', til: 'b' }],
    })
  })

  it('nøglerækkefølge er ikke en forskel, men et skift af art er', () => {
    const a = opretHistorik('f', { type: 't', a: 1, b: [] }).revisioner[0]!
    const b = opretHistorik('f', { b: [], a: 1, type: 't' }).revisioner[0]!
    const c = opretHistorik('f', { type: 't', a: 1, b: {} }).revisioner[0]!
    expect(sammenlignRevisioner(a, b)).toEqual({ tilfoejet: [], fjernet: [], aendret: [] })
    expect(sammenlignRevisioner(a, c).aendret).toEqual([{ sti: ['b'], fra: [], til: {} }])
  })
})
