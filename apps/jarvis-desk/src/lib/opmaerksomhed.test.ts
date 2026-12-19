import { describe, expect, it } from 'vitest'
import { skalKvittere } from './opmaerksomhed'

const overview = (tilstand: string, id = 's1') => ({ punkter: [{ session_id: id, tilstand }] } as any)

describe('skalKvittere', () => {
  it.each(['review', 'failed'])('acknowledges active-session %s', (s) => expect(skalKvittere(overview(s), 's1')).toBe(true))
  it('ignores running, another session, and missing input', () => {
    expect(skalKvittere(overview('running'), 's1')).toBe(false)
    expect(skalKvittere(overview('failed'), 's2')).toBe(false)
    expect(skalKvittere(null, 's1')).toBe(false)
  })
})
