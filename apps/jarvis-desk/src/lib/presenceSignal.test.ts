import { describe, expect, it } from 'vitest'
import { consumeInteraction, markInteraction } from './presenceSignal'

describe('presenceSignal', () => {
  it('counts startup as an interaction and consumes it once', () => {
    expect(consumeInteraction()).toBe(true)
    expect(consumeInteraction()).toBe(false)
  })

  it('makes a marked interaction consumable once', () => {
    markInteraction()
    expect(consumeInteraction()).toBe(true)
    expect(consumeInteraction()).toBe(false)
  })
})
