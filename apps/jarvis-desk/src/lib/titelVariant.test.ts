import { afterEach, describe, expect, it, vi } from 'vitest'
import { laesTitelVariant, TITEL_VARIANT_KEY } from './titelVariant'

describe('laesTitelVariant', () => {
  afterEach(() => { localStorage.clear(); vi.restoreAllMocks() })
  it.each(['original', 'organisk'] as const)('accepts %s', (v) => {
    localStorage.setItem(TITEL_VARIANT_KEY, v); expect(laesTitelVariant()).toBe(v)
  })
  it('falls back for glid, unknown, and unavailable storage', () => {
    localStorage.setItem(TITEL_VARIANT_KEY, 'ukendt'); expect(laesTitelVariant()).toBe('glid')
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
    expect(laesTitelVariant()).toBe('glid')
  })
})
