import { describe, expect, it } from 'vitest'
import { tankeFragment } from './tankeFragment'

describe('tankeFragment', () => {
  it('uses the last non-empty trimmed line', () => expect(tankeFragment(' første \n\n sidste ')).toBe('sidste'))
  it('returns empty for absent content', () => expect(tankeFragment(undefined)).toBe(''))
  it('cuts at a nearby word boundary', () => expect(tankeFragment('123456789 12345', 12)).toBe('123456789…'))
  it('keeps the full cut when no boundary exists at a small limit', () => {
    // lastIndexOf() is -1 when there is no space; -1 must never win the boundary check.
    expect(tankeFragment('abcdefghijklmnop', 8)).toBe('abcdefgh…')
  })
})
