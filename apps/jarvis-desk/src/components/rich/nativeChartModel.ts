/** Bounded chart contract shared by the existing native parser and SVG renderer. */
export type ChartSpec = {
  type: 'chart'; title: string; kind: 'line' | 'bar' | 'scatter' | 'pie'; labels: string[]
  series: Array<{ name: string; values: Array<number | null> }>
  mode?: 'grouped' | 'stacked'
  xAxis?: { type: 'category' | 'number' | 'date'; values: Array<number | string>; unit?: string }
  yAxis?: { unit?: string; count?: boolean; domain?: [number, number] }
  referenceBands?: Array<{ from: number; to: number; label: string }>
}
const obj = (v: unknown): Record<string, unknown> => v && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, unknown> : {}
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= 1e100
const isoDate = (v: unknown): v is string => {
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d{1,3})?(Z|[+-]\d{2}:\d{2}))?$/.test(v) || !Number.isFinite(Date.parse(v))) return false
  const day = v.slice(0, 10)
  return new Date(Date.parse(day)).toISOString().slice(0, 10) === day
}
const txt = (v: unknown, n = 60) => typeof v === 'string' ? v.slice(0, n) : ''
export function parseChart(raw: Record<string, unknown>): ChartSpec | null {
  const kind = raw.kind ?? 'line'
  if (!['line', 'bar', 'scatter', 'pie'].includes(String(kind))) return null
  if (raw.mode !== undefined && (!['grouped', 'stacked'].includes(String(raw.mode)) || kind !== 'bar')) return null
  if (!Array.isArray(raw.series) || !raw.series.length) return null
  const series: ChartSpec['series'] = []
  for (const entry of raw.series.slice(0, 4)) {
    const s = obj(entry), values = Array.isArray(s.values) ? s.values : s.points
    if (!Array.isArray(values) || !values.length) return null
    const bounded = values.slice(0, 40)
    if (bounded.some(v => v !== null && !finite(v)) || !bounded.some(finite)) return null
    if ((kind === 'line' || kind === 'bar') && bounded.filter(finite).length < 2) return null
    series.push({ name: txt(s.name), values: bounded as Array<number | null> })
  }
  const n = Math.max(...series.map(s => s.values.length))
  const labelsRaw = raw.xLabels ?? raw.labels ?? []
  if (!Array.isArray(labelsRaw)) return null
  const labels = labelsRaw.slice(0, 40).map(v => typeof v === 'number' ? String(v) : txt(v, 40))
  const spec: ChartSpec = { type: 'chart', title: txt(raw.title, 200), kind: kind as ChartSpec['kind'], labels, series }
  if (raw.mode) spec.mode = raw.mode as ChartSpec['mode']
  if (raw.xAxis !== undefined) {
    if (!raw.xAxis || typeof raw.xAxis !== 'object' || Array.isArray(raw.xAxis)) return null
    const a = obj(raw.xAxis), type = a.type ?? 'category'
    if (!['category', 'number', 'date'].includes(String(type))) return null
    const values = a.values ?? labels
    if (!Array.isArray(values) || values.length < n) return null
    const bounded = values.slice(0, 40)
    if (bounded.some(v => type === 'number' ? !finite(v) : type === 'date' ? !isoDate(v) : typeof v !== 'string' && !finite(v))) return null
    spec.xAxis = { type: type as 'category' | 'number' | 'date', values: bounded, unit: txt(a.unit, 30) }
  }
  if (raw.yAxis !== undefined) {
    if (!raw.yAxis || typeof raw.yAxis !== 'object' || Array.isArray(raw.yAxis)) return null
    const a = obj(raw.yAxis)
    if (a.count !== undefined && typeof a.count !== 'boolean') return null
    spec.yAxis = { unit: txt(a.unit, 30), count: a.count === true }
    if (a.domain !== undefined) {
      if (!Array.isArray(a.domain) || a.domain.length !== 2 || !a.domain.every(finite) || a.domain[0]! >= a.domain[1]!) return null
      spec.yAxis.domain = a.domain as [number, number]
    }
  }
  if (raw.referenceBands !== undefined) {
    if (!Array.isArray(raw.referenceBands) || raw.referenceBands.length > 8) return null
    spec.referenceBands = []
    for (const entry of raw.referenceBands) {
      const b = obj(entry)
      if (!finite(b.from) || !finite(b.to) || b.from >= b.to) return null
      spec.referenceBands.push({ from: b.from, to: b.to, label: txt(b.label) })
    }
  }
  if (kind === 'pie' && (series.length !== 1 || series[0]!.values.some(v => v === null || v < 0) || series[0]!.values.reduce<number>((s, v) => s + (v ?? 0), 0) <= 0)) return null
  const natural = chartGeometry({ ...spec, yAxis: { ...spec.yAxis, domain: undefined } }).domain
  if (spec.yAxis?.domain && (spec.yAxis.domain[0] > natural[0] || spec.yAxis.domain[1] < natural[1])) return null
  return spec
}
export function chartTicks([lo, hi]: [number, number], count = false): number[] {
  if (!count) return [0, .25, .5, .75, 1].map(f => lo + f * (hi - lo))
  const step = Math.max(1, Math.ceil((hi - lo) / 4))
  const first = Math.ceil(lo / step) * step
  return Array.from({ length: Math.min(6, Math.max(0, Math.floor((hi - first) / step) + 1)) }, (_, i) => first + i * step)
}
export function chartGeometry(spec: ChartSpec, visible = spec.series.map(() => true), start = 0, end = Math.max(...spec.series.map(s => s.values.length)) - 1) {
  const n = Math.max(...spec.series.map(s => s.values.length))
  const bars: Array<{ series: number; index: number; from: number; to: number }> = []
  const pos = Array(n).fill(0), neg = Array(n).fill(0)
  const values: number[] = []
  spec.series.forEach((s, si) => {
    if (!visible[si]) return
    s.values.forEach((v, i) => {
      if (v === null || i < start || i > end) return
      let from = 0
      if (spec.kind === 'bar' && spec.mode === 'stacked') { const acc = v < 0 ? neg : pos; from = acc[i]; acc[i] += v }
      if (spec.kind === 'bar') { bars.push({ series: si, index: i, from, to: from + v }); values.push(from, from + v) }
      else values.push(v)
    })
  })
  spec.referenceBands?.forEach(b => values.push(b.from, b.to))
  let lo = values.length ? Math.min(...values) : 0, hi = values.length ? Math.max(...values) : 1
  if (lo === hi) { const pad = Math.max(.5, Math.abs(lo) * .01); lo -= pad; hi += pad }
  const domain = spec.yAxis?.domain ?? [lo, hi] as [number, number]
  const coordinate = (i: number) => spec.xAxis?.type === 'number' ? Number(spec.xAxis.values[i]) : spec.xAxis?.type === 'date' ? Date.parse(String(spec.xAxis.values[i])) : i
  const coordinates = Array.from({ length: end - start + 1 }, (_, i) => coordinate(start + i))
  const xmin = Math.min(...coordinates), xmax = Math.max(...coordinates)
  // Numeric/date bars need half a slot beyond each endpoint, like category bars.
  const pad = spec.kind === 'bar' ? 155 / coordinates.length : 0
  return { domain, bars, n, y: (v: number) => 152 - (v - domain[0]) / (domain[1] - domain[0]) * 140,
    x: (i: number) => spec.kind === 'bar' && (!spec.xAxis || spec.xAxis.type === 'category') ? 40 + (i - start + .5) * 310 / coordinates.length : xmax === xmin ? 195 : 40 + pad + (coordinate(i) - xmin) / (xmax - xmin) * (310 - 2 * pad) }
}
export const chartLabel = (spec: ChartSpec, i: number) => String(spec.xAxis?.values[i] ?? spec.labels[i] ?? i + 1)
