import { describe, expect, it } from 'vitest'
import { registrerSkaerm, skaermFor } from './skaermRegister'

const screen = (sessionId: string, marker: string) => ({ sessionId, marker, flade: 'chat', aabne: () => [], vis: () => null, luk: () => null } as any)

describe('skaermRegister', () => {
  it('returns the most recently registered screen for a session', () => {
    const a = screen('s', 'a'); const b = screen('s', 'b'); const offA = registrerSkaerm(a); const offB = registrerSkaerm(b)
    expect((skaermFor('s') as any).marker).toBe('b'); offB(); expect((skaermFor('s') as any).marker).toBe('a'); offA()
  })
  it('removes only the exact registered object', () => {
    const a = screen('x', 'a'); const off = registrerSkaerm(a); off(); expect(skaermFor('x')).toBeUndefined()
  })
})
