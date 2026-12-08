import { describe, expect, it } from 'vitest'
import { opretHistorik, type FladeSpec } from './fladeRevisioner'
import { instantiérSkabelon, opretSkabelon, skabelonFraRevision, type FladeSkabelon, type SkabelonResultat } from './fladeSkabeloner'

const grund: FladeSpec = { type: 'table', title: 'Drift', columns: ['navn'], rows: [['api']] }

function ok(r: SkabelonResultat): FladeSkabelon {
  if (!r.ok) throw new Error(r.fejl.kode)
  return r.skabelon
}

const skabelon = () => ok(opretSkabelon('drift', grund, [
  { navn: 'titel', sti: ['title'] },
  { navn: 'raekker', sti: ['rows'] },
]))

describe('instantiérSkabelon', () => {
  it('udfylder whitelistede felter uden at røre skabelonen', () => {
    const s = skabelon()
    expect(instantiérSkabelon(s, { titel: 'Nat' })).toEqual({ ok: true, spec: { ...grund, title: 'Nat' } })
    expect(s.spec.title).toBe('Drift')
  })

  it('afviser ukendte felter — også blandet med kendte', () => {
    expect(instantiérSkabelon(skabelon(), { titel: 'x', type: 'html' }))
      .toEqual({ ok: false, fejl: { kode: 'ukendt_felt', felter: ['type'] } })
    const proto = JSON.parse('{"__proto__": "x"}') as Record<string, string>
    expect(instantiérSkabelon(skabelon(), proto)).toMatchObject({ ok: false, fejl: { kode: 'ukendt_felt' } })
  })

  it('afviser forkert art og alt der ikke er data', () => {
    const fejl = { ok: false, fejl: { kode: 'ugyldig_vaerdi', felt: 'titel' } }
    expect(instantiérSkabelon(skabelon(), { titel: { type: 'html' } })).toEqual(fejl)
    expect(instantiérSkabelon(skabelon(), { titel: (() => 'x') as unknown as string })).toEqual(fejl)
  })

  it('en funktionsstreng forbliver en streng', () => {
    const r = instantiérSkabelon(skabelon(), { titel: '() => alert(1)' })
    expect(r.ok && r.spec.title).toBe('() => alert(1)')
  })
})

describe('opretSkabelon', () => {
  it.each([
    ['sti der ikke findes', [{ navn: 'a', sti: ['mangler'] }]],
    ['prototype-sti', [{ navn: 'a', sti: ['__proto__'] }]],
    ['fladens type', [{ navn: 'a', sti: ['type'] }]],
    ['tom sti', [{ navn: 'a', sti: [] }]],
    ['dobbelt navn', [{ navn: 'a', sti: ['title'] }, { navn: 'a', sti: ['rows'] }]],
    ['overlappende stier', [{ navn: 'a', sti: ['rows'] }, { navn: 'b', sti: ['rows', 0] }]],
  ])('afviser %s', (_, felter) => {
    expect(opretSkabelon('s', grund, felter)).toMatchObject({ ok: false, fejl: { kode: 'ugyldigt_felt' } })
  })

  it('afviser tomt navn', () => {
    expect(opretSkabelon('  ', grund, [])).toEqual({ ok: false, fejl: { kode: 'tomt_navn' } })
  })
})

describe('skabelonFraRevision', () => {
  const h = opretHistorik('f', grund)

  it('bygger på den valgte revision med de angivne felter', () => {
    const s = ok(skabelonFraRevision(h, 1, 'fra-rev', [{ navn: 'celle', sti: ['rows', 0, 0] }]))
    const r = instantiérSkabelon(s, { celle: 'db' })
    expect(r.ok && r.spec.rows).toEqual([['db']])
  })

  it('uden felter må intet udfyldes', () => {
    expect(instantiérSkabelon(ok(skabelonFraRevision(h, 1, 'tom')), { title: 'x' })).toMatchObject({ ok: false })
  })

  it('ukendt revision giver typet fejl', () => {
    expect(skabelonFraRevision(h, 4, 's')).toEqual({ ok: false, fejl: { kode: 'ukendt_revision', revision: 4 } })
  })
})
