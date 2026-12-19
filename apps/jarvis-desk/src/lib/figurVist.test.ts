import { afterEach, describe, expect, it, vi } from 'vitest'
import { saetFigurVist } from './figurVist'

describe('saetFigurVist', () => {
  afterEach(() => { delete (window as any).jarvisDesk })
  it('returns false without the Electron bridge', async () => expect(await saetFigurVist(true)).toBe(false))
  it('returns the bridge result and broadcasts it', async () => {
    ;(window as any).jarvisDesk = { figur: { saetVist: vi.fn().mockResolvedValue(false) } }
    const l = vi.fn(); window.addEventListener('jarvis-figur-vist', l, { once: true })
    expect(await saetFigurVist(true)).toBe(false); expect((l.mock.calls[0]![0] as CustomEvent).detail).toBe(false)
  })
})
