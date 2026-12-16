import { describe, expect, it } from 'vitest'
import { klipTegn, tegnTal } from './tekstKlip'

describe('tekstKlip', () => {
  it('counts emoji as one code point', () => expect(tegnTal('A😀B')).toBe(3))
  it('never leaves a split surrogate pair', () => expect(klipTegn('A😀BC', 3)).toBe('A😀…'))
  it('trims whitespace before the ellipsis', () => expect(klipTegn('ab cd', 4)).toBe('ab…'))
  it('does not alter text within the limit', () => expect(klipTegn('abc', 3)).toBe('abc'))
})
