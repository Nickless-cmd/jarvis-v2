import { erFejlet, grupperArbejde, menneskeTilstand } from './arbejdeTilstand'
import type { McRun } from './mcTypes'

const run = (over: Partial<McRun> = {}): McRun => ({
  run_id: 'visible-1',
  lane: 'primary',
  provider: 'deepseek',
  model: 'deepseek-v4-flash',
  status: 'completed',
  started_at: '2026-09-02T12:00:00Z',
  finished_at: '2026-09-02T12:01:00Z',
  text_preview: 'Tjekkede disken.',
  ...over
})

describe('menneske-tilstand aflæses af felter der findes', () => {
  it('kørende arbejde kræver ingen handling', () => {
    const t = menneskeTilstand(run({ status: 'running', finished_at: null }))
    expect(t.tilstand).toBe('Kører nu')
    expect(t.naeste).toMatch(/Ingen handling nødvendig/)
  })

  it('ventende arbejde peger på Godkend-fanen', () => {
    const t = menneskeTilstand(run({ status: 'running', finished_at: null }), true)
    expect(t.tilstand).toBe('Venter på dig')
    expect(t.naeste).toMatch(/Godkend/)
  })

  it('fejlet arbejde viser serverens egen fejltekst når den findes', () => {
    const t = menneskeTilstand(run({ status: 'failed', error: 'Disken var fuld.' }))
    expect(t.tilstand).toBe('Fejlede')
    expect(t.naeste).toBe('Disken var fuld.')
  })

  it('fejlet arbejde uden fejltekst beder ikke om et gæt', () => {
    const t = menneskeTilstand(run({ status: 'failed', error: null }))
    expect(t.tilstand).toBe('Fejlede')
    expect(t.naeste).toMatch(/Åbn opgaven/)
  })

  it('afbrudt og stoppet er ikke det samme', () => {
    expect(menneskeTilstand(run({ status: 'interrupted' })).tilstand).toBe('Blev afbrudt')
    expect(menneskeTilstand(run({ status: 'cancelled' })).tilstand).toBe('Stoppet')
  })

  it('færdigt arbejde siger færdig, ikke «completed»', () => {
    expect(menneskeTilstand(run()).tilstand).toBe('Færdig')
  })

  it('en ukendt status vises rå frem for opfundet', () => {
    const t = menneskeTilstand(run({ status: 'mystisk-ny-status' }))
    expect(t.tilstand).toBe('mystisk-ny-status')
  })
})

describe('gruppering: det der kræver et menneske først', () => {
  it('ventende, kørende og fejlede drukner ikke i afsluttede', () => {
    const runs = [
      run({ run_id: 'faerdig-1' }),
      run({ run_id: 'fejlet-1', status: 'failed' }),
      run({ run_id: 'koerer-1', status: 'running', finished_at: null }),
      run({ run_id: 'venter-1', status: 'running', finished_at: null }),
      run({ run_id: 'faerdig-2' })
    ]
    const grupper = grupperArbejde(runs, new Set(['venter-1']))
    expect(grupper.map((g) => g.label)).toEqual([
      'Venter på dig',
      'Kører nu',
      'Fejlede eller blev afbrudt',
      'Afsluttet'
    ])
    expect(grupper.map((g) => g.runs.map((r) => r.run_id))).toEqual([
      ['venter-1'],
      ['koerer-1'],
      ['fejlet-1'],
      ['faerdig-1', 'faerdig-2']
    ])
  })

  it('stoppet med vilje er afsluttet, ikke fejlet', () => {
    expect(erFejlet(run({ status: 'cancelled' }))).toBe(false)
    const grupper = grupperArbejde([run({ status: 'cancelled' })])
    expect(grupper.map((g) => g.gruppe)).toEqual(['afsluttet'])
  })

  it('tomme grupper vises ikke', () => {
    expect(grupperArbejde([])).toEqual([])
    expect(grupperArbejde([run()]).map((g) => g.gruppe)).toEqual(['afsluttet'])
  })
})
