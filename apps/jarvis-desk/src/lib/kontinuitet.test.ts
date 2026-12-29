import { describe, expect, it } from 'vitest'
import { formatAlder, jobVisning, kildeLinje, leveringVisning, statusForklaring } from './kontinuitet'
import type { KontinuitetJob } from './apiCentral'

const job = (over: Partial<KontinuitetJob> = {}): KontinuitetJob => ({
  last_tick_at: 'x', age_s: 12, interval_s: 30, stale: false, status: 'ok', added: 0, error: null,
  ticks: 5, pending: 0, lost: 0, degraded: false, last_bus_id: 1, ...over,
})

describe('kontinuitet-formattering', () => {
  it('formatterer alder og siger umålt for manglende tal — aldrig 0', () => {
    expect(formatAlder(30)).toBe('30 s')
    expect(formatAlder(180)).toBe('3 min')
    expect(formatAlder(7200)).toBe('2.0 t')
    expect(formatAlder(null)).toBe('umålt')
    expect(formatAlder(undefined)).toBe('umålt')
  })

  it('job: uden hjerteslag er umålt, stille og fejl er dårligt, ellers ok', () => {
    expect(jobVisning({ measured: false })).toEqual({
      tekst: 'Jobbet har intet hjerteslag (aldrig kørt, eller umålt).', tone: 'umaalt' })
    expect(jobVisning(undefined).tone).toBe('umaalt')
    expect(jobVisning(job({ stale: true, age_s: 900 }))).toEqual({
      tekst: 'Jobbet står stille — sidste tick for 15 min siden · 5 tick siden start.', tone: 'daarlig' })
    expect(jobVisning(job({ error: 'OSError' })).tekst).toContain('fejler (OSError)')
    expect(jobVisning(job({ status: 'disabled' })).tone).toBe('advarsel')
    expect(jobVisning(job())).toEqual({
      tekst: 'Jobbet kører — sidste tick for 12 s siden · 5 tick siden start.', tone: 'ok' })
  })

  it('et stille job slår en fejl: stale vinder så man ikke ser et gammelt «fejler»', () => {
    expect(jobVisning(job({ stale: true, error: 'OSError' })).tekst).toMatch(/^Jobbet står stille/)
  })

  it('levering: umålt, forældet, nedsat, ok', () => {
    expect(leveringVisning(undefined)).toEqual({ tekst: 'Umålt', tone: 'umaalt' })
    expect(leveringVisning({ measured: false })).toEqual({ tekst: 'Umålt', tone: 'umaalt' })
    expect(leveringVisning({ pending: 3, lost: 1, degraded: true, stale: true }))
      .toEqual({ tekst: '3 ventende · 1 tabt — FORÆLDET (jobbet står stille)', tone: 'daarlig' })
    expect(leveringVisning({ pending: 3, lost: 0, degraded: true })).toEqual({ tekst: '3 ventende · 0 tabt — nedsat', tone: 'advarsel' })
    expect(leveringVisning({ pending: 0, lost: 0, degraded: false })).toEqual({ tekst: '0 ventende · 0 tabt', tone: 'ok' })
  })

  it('kilde uden gode data står som det og ikke som en alder', () => {
    expect(kildeLinje({ last_good: null, age_s: null, enabled: false })).toBe('ingen god opdatering')
    expect(kildeLinje({ last_good: '2026-12-29T12:00:00Z', age_s: 180, enabled: true }))
      .toBe('2026-12-29T12:00:00Z · 3 min siden')
  })

  it('hver ikke-ok status har sin egen forklaring', () => {
    expect(statusForklaring({ status: 'ok' })).toBeNull()
    expect(statusForklaring({ status: 'not_started' })).toMatch(/findes ikke endnu/)
    expect(statusForklaring({ status: 'refresh_pending' })).toMatch(/gamle tal vises ikke/)
    expect(statusForklaring({ status: 'empty' })).toMatch(/ikke publiceret en revision/)
    expect(statusForklaring({ status: 'unavailable', reason: 'OperationalError' })).toBe('Fladen kunne ikke læses (OperationalError).')
    expect(statusForklaring({ status: 'mærkelig' })).toBe('Ukendt status: mærkelig')
  })
})
