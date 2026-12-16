import { describe, expect, it, vi } from 'vitest'
import { canvasBesked, onCanvasSend, sendCanvas } from './canvasBus'

describe('canvasBus', () => {
  it('reports whether any listener received the canvas', () => {
    expect(sendCanvas({ titel: 'T', tekst: 'X' })).toBe(false)
    const l = vi.fn(); const off = onCanvasSend(l)
    expect(sendCanvas({ titel: 'T', tekst: 'X' })).toBe(true); expect(l).toHaveBeenCalledWith({ titel: 'T', tekst: 'X' }); off()
  })
  it('keeps delivering after a listener throws', () => {
    const bad = onCanvasSend(() => { throw new Error('x') }); const l = vi.fn(); const off = onCanvasSend(l)
    expect(sendCanvas({ titel: 'T', tekst: 'X' })).toBe(true); expect(l).toHaveBeenCalled(); bad(); off()
  })
  it('fences the document in the outgoing message', () => {
    expect(canvasBesked({ titel: 'Plan', tekst: 'abc' })).toContain('«Plan»')
    expect(canvasBesked({ titel: 'Plan', tekst: 'abc' })).toContain('```\nabc\n```')
  })
})
