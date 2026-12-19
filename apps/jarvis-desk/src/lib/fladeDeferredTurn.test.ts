import { describe, expect, it } from 'vitest'
import { FladeDeferredTurnContext } from './fladeDeferredTurn'

describe('FladeDeferredTurnContext', () => {
  it('denies deferred turns without an explicit provider', () => {
    expect((FladeDeferredTurnContext as unknown as { _currentValue: unknown })._currentValue).toBeNull()
  })
})
