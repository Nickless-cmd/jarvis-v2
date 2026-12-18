import { describe, expect, it } from 'vitest'
import { parseNativeRichSpec } from './parseNativeRich'

// Scenarie 77: maaler hvad parseren haandhaever. Der er INTET samlet byte-/node-loft.
function box(d: number): unknown {
  return d === 0 ? { type: 'text', text: 'x' } : { type: 'box', title: 't', children: [box(d - 1)] }
}
describe('parseNativeRichSpec lofter', () => {
  it('box-dybde over BOX_MAX_DYBDE afvises', () => {
    expect(parseNativeRichSpec(JSON.stringify(box(10)))).toBeNull()
  })
  it('table rækker/kolonner klippes til 100/12', () => {
    const spec = { type: 'table', title: 't', columns: Array.from({ length: 30 }, (_, i) => `c${i}`),
      rows: Array.from({ length: 500 }, () => Array.from({ length: 30 }, () => 'v')) }
    const r = parseNativeRichSpec(JSON.stringify(spec)) as { columns: string[]; rows: string[][] } | null
    expect(r?.columns.length).toBe(12)
    expect(r?.rows.length).toBe(100)
  })
})
