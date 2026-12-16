import { describe, expect, it } from 'vitest'
import { tankeFragment } from './tankeFragment'

describe('tankeFragment', () => {
  it('uses the last non-empty trimmed line', () => expect(tankeFragment(' første \n\n sidste ')).toBe('sidste'))
  it('returns empty for absent content', () => expect(tankeFragment(undefined)).toBe(''))
  it('cuts at a nearby word boundary', () => expect(tankeFragment('123456789 12345', 12)).toBe('123456789…'))
  it('documents the current extra-character loss when no boundary exists at a small limit', () => {
    // Bug: lastIndexOf() is -1, but -1 > maks - 20 for small limits, so slice(0, -1) wins.
    expect(tankeFragment('abcdefghijklmnop', 8)).toBe('abcdefg…')
  })
})
