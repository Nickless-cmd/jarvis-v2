import { describe, expect, it } from 'vitest'
import { parseShared, sharedValues, projectShared, updateShared } from './nativeShared'
const children: any[] = [
  { type: 'control', fields: [{ kind: 'slider', bind: 'ram', min: 32, max: 128, step: 16, value: 32 }] },
  { type: 'stats', items: [{ label: 'Hypothetical headroom GiB', value: '8' }] },
  { type: 'chart', series: [{ values: [24, 8] }] },
  { type: 'scene', elements: [{ kind: 'rect', w: '25' }] },
]
const raw = { bindings: [{ bind: 'ram', owner: 0 }], derived: [{ bind: 'free', expr: 'ram - 24' }], projections: [
  { child: 1, path: ['items', 0, 'value'], expr: 'free' },
  { child: 2, path: ['series', 0, 'values', 1], expr: 'free' },
  { child: 3, path: ['elements', 0, 'w'], expr: 'free / ram * 100' },
] }
describe('composition-owned local bindings', () => {
  it('updates three projections at five independently calculated capacities', () => {
    const spec = parseShared(raw, children)!
    expect(spec).not.toBeNull()
    for (const [ram, free, width] of ([[32,8,25],[48,24,50],[64,40,62.5],[96,72,75],[128,104,81.25]] as const)) {
      const state = updateShared(spec, {}, 'ram', ram)!
      const values = sharedValues(spec, state)!
      expect(values.free).toBe(free)
      const projected = projectShared(spec, children, values)!
      expect(projected[1].items[0].value).toBe(String(free))
      expect(projected[2].series[0].values[1]).toBe(free)
      expect(projected[3].elements[0].w).toBe(String(width))
    }
    expect(children[2].series[0].values[1]).toBe(8)
    expect(sharedValues(spec, {}).ram).toBe(32)
  })
  it('rejects duplicate owners, unknown dependencies, cycles and dangerous targets', () => {
    expect(parseShared({...raw, bindings: [...raw.bindings, raw.bindings[0]]}, children)).toBeNull()
    for (const expr of ['missing + 1', 'free + 1', 'ram.constructor', 'pow(2,999999)', '1 / 0']) {
      expect(parseShared({...raw, derived: [{bind:'free',expr}]}, children)).toBeNull()
    }
    expect(parseShared({...raw, projections:[{child:0,path:['fields',0,'max'],expr:'ram'}]},children)).toBeNull()
  })
  it('rejects nonfinite, unknown and out of bounds writes; preserves only compatible snapshot values', () => {
    const spec = parseShared(raw, children)!
    for (const value of [NaN, Infinity, 15, 129]) expect(updateShared(spec, {}, 'ram', value)).toBeNull()
    expect(updateShared(spec, {}, 'other', 32)).toBeNull()
    expect(sharedValues(spec, {ram:64, unrelated:99}).ram).toBe(64)
    expect(sharedValues(spec, {ram:999}).ram).toBe(32)
  })
})

it('rejects a derived singularity reached by a local edit', () => {
  const spec = parseShared({...raw, derived:[{bind:'free',expr:'1 / (64 - ram)'}]}, children)!
  expect(spec).not.toBeNull()
  expect(updateShared(spec,{},'ram',64)).toBeNull()
})

it('reconciles all five selected capacities in the frozen offline fixture', async () => {
  const { readFileSync } = await import('node:fs')
  const fixture = JSON.parse(readFileSync('../../docs/analysis/iu2-s1s4/capacity-shared.json', 'utf8'))
  const spec = parseShared(fixture.shared,fixture.children)!
  expect(spec).not.toBeNull()
  for (const [ram, free, width] of ([[32,8,25],[48,24,50],[64,40,62.5],[96,72,75],[128,104,81.25]] as const)) {
    const result = projectShared(spec, fixture.children, sharedValues(spec,{ram}))!
    expect(result[0]!.elements[0].w).toBe(String(width))
    expect(result[1]!.items[1].value).toBe(String(free))
    expect(result[2]!.series[0].values).toEqual([24,ram])
    expect(result[3]!.series[0].values).toEqual([18,20,22,24])
  }
})

it('rejects a projection singularity before replacing the interactive view', () => {
  const spec = parseShared({...raw,projections:[{child:1,path:['items',0,'value'],expr:'1 / (64 - ram)'}]},children)!
  expect(spec).not.toBeNull()
  expect(updateShared(spec,{},'ram',64)).toBeNull()
})
