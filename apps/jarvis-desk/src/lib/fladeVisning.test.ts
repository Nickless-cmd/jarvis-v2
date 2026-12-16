import { describe, expect, it } from 'vitest'
import { fladeStatus, settleKontrol, taelElementer, vaelgVisning } from './fladeVisning'

describe('fladeVisning', () => {
  it('prefers a new spec, otherwise preserves the last working one', () => {
    expect(vaelgVisning('new', 'old')).toEqual({ spec: 'new', fallback: false })
    expect(vaelgVisning(null, 'old')).toEqual({ spec: 'old', fallback: true })
    expect(vaelgVisning(null, null)).toEqual({ spec: null, fallback: false })
  })
  it('prioritizes source streaming over all later status reasons', () => {
    expect(fladeStatus({ isSourceStreaming: true, hostMessageIsStreaming: true, fallback: true, afvigelser: ['x'] })).toContain('sidste virkende')
  })
  it('counts type and scene-kind nodes recursively', () => {
    expect(taelElementer({ type: 'root', children: [{ kind: 'rect' }, { nope: true }], nested: { type: 'text' } })).toBe(3)
  })
  it('reports compile, missing-render, and blank-DOM deviations', () => {
    const p = { rod: {}, program: [{}, {}], konstanter: [], diagnostik: [{ sti: '$.x', grund: 'bad' }], trunkeret: false } as any
    expect(settleKontrol(p, { type: 'root' }, ' ').afvigelser).toEqual([
      '1 element kunne ikke kompileres og er udeladt', '1 af 2 elementer blev ikke tegnet', 'fladen blev tegnet uden synlig tekst',
    ])
  })
})
