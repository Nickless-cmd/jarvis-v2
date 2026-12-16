import { describe, expect, it, vi } from 'vitest'
import { bestilStemme, onStemmeBud, tagStemmeBud } from './figurBud'

describe('figurBud', () => {
  it('retains a bid until it is taken once', () => {
    tagStemmeBud(); bestilStemme()
    expect(tagStemmeBud()).toBe(true); expect(tagStemmeBud()).toBe(false)
  })
  it('notifies current listeners and supports unsubscribe', () => {
    const l = vi.fn(); const off = onStemmeBud(l)
    bestilStemme(); off(); bestilStemme()
    expect(l).toHaveBeenCalledTimes(1); tagStemmeBud()
  })
})
