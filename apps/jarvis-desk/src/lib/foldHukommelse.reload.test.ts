import { beforeEach, describe, expect, it, vi } from 'vitest'

describe('foldhukommelse ved genindlæsning', () => {
  beforeEach(() => { sessionStorage.clear(); vi.resetModules() })

  it('genfinder brugerens valg for samme tur efter at JavaScript er indlæst igen', async () => {
    const first = await import('./foldHukommelse')
    first.skrivFold('run-one', true)
    first.skrivFold('run-two', false)
    vi.resetModules()
    const reloaded = await import('./foldHukommelse')
    expect(reloaded.laesFold('run-one')).toBe(true)
    expect(reloaded.laesFold('run-two')).toBe(false)
    expect(reloaded.laesFold('other-run')).toBeUndefined()
  })
})
