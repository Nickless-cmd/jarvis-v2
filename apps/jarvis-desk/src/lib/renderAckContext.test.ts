import { describe, expect, it } from 'vitest'
import { RenderAckContext } from './renderAckContext'

describe('RenderAckContext', () => {
  it('is closed by default when no chat provider is mounted', () => {
    expect((RenderAckContext as unknown as { _currentValue: unknown })._currentValue).toBeNull()
  })
})
