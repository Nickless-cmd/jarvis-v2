import { afterEach, describe, expect, it } from 'vitest'
import { updatesBridge } from './updatesBridge'

describe('updatesBridge', () => {
  afterEach(() => { delete (window as any).jarvisDesk })

  it('returns undefined outside Electron', () => {
    expect(updatesBridge()).toBeUndefined()
  })

  it('returns the exact preload bridge', () => {
    const updates = { download: () => Promise.resolve() }
    ;(window as any).jarvisDesk = { updates }
    expect(updatesBridge()).toBe(updates)
  })
})
