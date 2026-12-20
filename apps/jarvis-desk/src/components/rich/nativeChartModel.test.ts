import { describe, it, expect } from 'vitest'
import { parseChart, chartGeometry, chartTicks } from './nativeChartModel'
const base = { type: 'chart', series: [{ name: 'A', values: [2, null, 6] }] }
describe('chart data and geometry', () => {
  it('retains missing positions and rejects nonfinite values', () => {
    expect(parseChart(base)?.series[0]!.values).toEqual([2, null, 6])
    expect(parseChart({ ...base, series: [{ values: [2, Infinity] }] })).toBeNull()
  })
  it('uses zero baseline for positive and negative grouped bars', () => {
    const g = chartGeometry(parseChart({ ...base, kind: 'bar', series: [{ values: [-4, 6, 0] }] })!)
    expect(g.domain).toEqual([-4, 6])
    expect(g.y(0)).toBeCloseTo(96)
    expect(g.bars.map(b => [b.from, b.to])).toEqual([[0, -4], [0, 6], [0, 0]])
  })
  it('stacks positive and negative values independently', () => {
    const g = chartGeometry(parseChart({ kind: 'bar', mode: 'stacked', series: [{ values: [-2, 4] }, { values: [-3, 6] }] })!)
    expect(g.domain).toEqual([-5, 10])
    expect(g.bars.map(b => [b.from, b.to])).toEqual([[0, -2], [0, 4], [-2, -5], [4, 10]])
  })
  it('uses actual numeric and date distances', () => {
    const n = parseChart({ ...base, xAxis: { type: 'number', values: [0, 1, 10] } })!
    const g = chartGeometry(n)
    expect(g.x(1)).toBeCloseTo(71)
    const d = parseChart({ ...base, xAxis: { type: 'date', values: ['2026-01-01', '2026-01-02', '2026-01-11'] } })!
    expect(chartGeometry(d).x(1)).toBeCloseTo(71)
  })
  it('rejects invalid pie and invalid domain without inventing data', () => {
    for (const values of [[0, 0], [-1, 2], [1, null]]) expect(parseChart({ kind: 'pie', series: [{ values }] })).toBeNull()
    expect(parseChart({ kind: 'pie', series: [{ values: [0, 2] }] })).not.toBeNull()
    expect(parseChart({ ...base, yAxis: { domain: [3, 5] } })).toBeNull()
    expect(parseChart({ ...base, xAxis: { type: 'number', values: [1] } })).toBeNull()
  })
  it('uses integer ticks and includes reference bands in domain', () => {
    expect(chartTicks([0, 3], true)).toEqual([0, 1, 2, 3])
    const g = chartGeometry(parseChart({ ...base, referenceBands: [{ from: -2, to: 8, label: 'Target' }] })!)
    expect(g.domain).toEqual([-2, 8])
  })
})
it('rejects invalid calendar dates and malformed axis objects', () => {
  expect(parseChart({ ...base, xAxis: { type: 'date', values: ['2026-02-30', '2026-03-01', '2026-03-02'] } })).toBeNull()
  expect(parseChart({ ...base, xAxis: null })).toBeNull()
  expect(parseChart({ ...base, yAxis: [] })).toBeNull()
})
it('keeps constant large finite data geometry finite', () => {
  const g = chartGeometry(parseChart({ series: [{ values: [1e30, 1e30] }] })!)
  expect(Number.isFinite(g.y(1e30))).toBe(true)
})
it('keeps exact bounded positions and legacy aliases', () => {
  const spec = parseChart({ labels: ['a', 'b', 'c'], series: [{ points: [1, null, 2, ...Array(40).fill(3)] }] })!
  expect(spec.series[0]!.values).toHaveLength(40)
  expect(spec.series[0]!.values.slice(0, 3)).toEqual([1, null, 2])
  expect(spec.labels).toEqual(['a', 'b', 'c'])
})
it('retains the existing minimum two measured line/bar points', () => {
  expect(parseChart({ series: [{ values: [42] }] })).toBeNull()
  expect(parseChart({ kind: 'bar', series: [{ values: [42, null] }] })).toBeNull()
  expect(parseChart({ kind: 'scatter', series: [{ values: [42] }] })).not.toBeNull()
})
