import { afterEach, describe, expect, it, vi } from 'vitest'
import { alder, FORAELDET_MS, frisk, kildeFejl, kildeNote, kildeSvar, nyKilde } from './kilde'

describe('kilde', () => {
  afterEach(() => vi.useRealTimers())
  it('distinguishes unknown, failed, fresh, and stale sources', () => {
    expect(kildeNote(nyKilde())).toBe('Henter…')
    expect(kildeNote(kildeFejl(nyKilde()))).toBe('Kunne ikke hentes')
    const k = { data: 1, at: 1000, fejlet: false }
    expect(frisk(k, 1000 + FORAELDET_MS - 1)).toBe(true)
    expect(frisk(k, 1000 + FORAELDET_MS)).toBe(false)
    expect(kildeNote(k, 47000)).toBe('Forældet · 46 sek gammel')
  })
  it.each([[59_000, '59 sek'], [60_000, '1 min'], [3600_000, '1 t'], [86400_000, '1 d'], [-1, '0 sek']])('formats %s ms', (ms, text) => expect(alder(ms as number)).toBe(text))
  it('timestamps a successful answer', () => {
    vi.useFakeTimers(); vi.setSystemTime(1234); expect(kildeSvar('x')).toEqual({ data: 'x', at: 1234, fejlet: false })
  })
})
