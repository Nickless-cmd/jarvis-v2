import { describe, expect, it, vi } from 'vitest'
import { emitHighlight, onHighlight } from './fileTreeHighlight'

describe('fileTreeHighlight', () => {
  it('uses repo scope by default and isolates throwing listeners', () => {
    const bad = onHighlight(() => { throw new Error('boom') }); const good = vi.fn(); const off = onHighlight(good)
    emitHighlight('src/a.ts')
    expect(good).toHaveBeenCalledWith('src/a.ts', 'repo'); bad(); off()
  })
  it('does not call an unsubscribed listener', () => {
    const l = vi.fn(); const off = onHighlight(l); off(); emitHighlight('x', 'workstation')
    expect(l).not.toHaveBeenCalled()
  })
})
