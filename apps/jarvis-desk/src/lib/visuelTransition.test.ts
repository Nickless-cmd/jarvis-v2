import { describe, expect, it } from 'vitest'
import { visuelTransitionTilCss } from './visuelTransition'

describe('visuelTransitionTilCss', () => {
  it('maps duration transitions and supplies default easing', () => {
    expect(visuelTransitionTilCss({ model: 'duration', durationMs: 120, crossfade: true })).toEqual({ crossfade: true, durationMs: 120, easing: 'ease-in-out' })
    expect(visuelTransitionTilCss({ model: 'duration', durationMs: 50, curve: 'linear', crossfade: false }).easing).toBe('linear')
  })
  it.each([0, -1, Infinity, NaN])('rejects invalid duration %s', (durationMs) => {
    expect(() => visuelTransitionTilCss({ model: 'duration', durationMs, crossfade: false })).toThrow('greater than 0')
  })
})
