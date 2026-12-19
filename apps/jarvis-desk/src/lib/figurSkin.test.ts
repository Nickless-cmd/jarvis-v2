import { afterEach, describe, expect, it, vi } from 'vitest'
import { saetFigurSkin } from './figurSkin'

describe('saetFigurSkin', () => {
  afterEach(() => { delete (window as any).jarvisDesk })
  it('keeps the requested skin without a bridge', async () => expect(await saetFigurSkin('puls')).toBe('puls'))
  it('uses and broadcasts the normalized bridge result', async () => {
    ;(window as any).jarvisDesk = { figur: { saetSkin: vi.fn().mockResolvedValue('ansigt') } }
    const l = vi.fn(); window.addEventListener('jarvis-figur-skin', l, { once: true })
    expect(await saetFigurSkin('puls')).toBe('ansigt'); expect((l.mock.calls[0]![0] as CustomEvent).detail).toBe('ansigt')
  })
})
