import { useState } from 'react'
import './NativeChart.css'
import { chartGeometry, chartLabel, chartTicks, type ChartSpec } from './nativeChartModel'

/** Existing inline SVG chart, with bounded local controls; no action/network API. */
export function NativeChart({ spec }: { spec: ChartSpec }) {
  const [hidden, setHidden] = useState<string[]>([])
  const [range, setRange] = useState<[number, number] | null>(null)
  const [detail, setDetail] = useState(0)
  const keys = spec.series.map((s, i) => `${i}:${s.name}`)
  const visible = keys.map(k => !hidden.includes(k))
  const n = Math.max(...spec.series.map(s => s.values.length))
  const start = Math.min(range?.[0] ?? 0, Math.max(0, n - 2)), end = Math.max(start + 1, Math.min(range?.[1] ?? n - 1, n - 1))
  const g = chartGeometry(spec, visible, start, Math.min(end, n - 1))
  const unit = spec.yAxis?.unit ? ` ${spec.yAxis.unit}` : ''
  const value = (v: number | null | undefined) => v == null ? 'Ingen data' : `${v}${unit}`
  const point = Math.min(detail, n - 1)
  const indexes = Array.from({ length: n }, (_, i) => i)
  const shown = indexes.filter(i => i >= start && i <= end)
  const active = visible.filter(Boolean).length
  const groupWidth = Math.min(310 / shown.length, ...shown.slice(1).map((i, j) => Math.abs(g.x(i) - g.x(shown[j]!)) || 310)) * .8
  let angle = -Math.PI / 2
  const total = spec.series[0]!.values.reduce<number>((s, v) => s + (v ?? 0), 0)
  const accessibleName = `${({line:'Linjegraf',bar:'Søjler',scatter:'Punktgraf',pie:'Cirkeldiagram'})[spec.kind]}: ${spec.title || 'Graf'}. ${spec.series.map(s => `${s.name}: ${s.values.map((v,i) => `${chartLabel(spec,i)} ${value(v)}`).join(', ')}`).join('; ')}. Alle værdier findes også i datatabellen.`
  return <section className="native-rich native-chart" aria-label={spec.title || 'Graf'}>
    {spec.title && <h4>{spec.title}</h4>}
    <svg viewBox="0 0 360 176" className="native-chart-svg" role="img" aria-label={accessibleName}>
      {spec.kind !== 'pie' && <>
        {spec.referenceBands?.map((b, i) => <rect key={i} x={40} y={g.y(b.to)} width={310} height={g.y(b.from) - g.y(b.to)} fill="currentColor" opacity={.1}><title>{b.label}: {value(b.from)}–{value(b.to)}</title></rect>)}
        {chartTicks(g.domain, spec.yAxis?.count).map((v, i) => <g key={i}><line x1={40} y1={g.y(v)} x2={350} y2={g.y(v)} className="native-chart-gitter" /><text x={34} y={g.y(v) + 3.5} className="native-chart-akse-tekst" textAnchor="end">{Number(v.toPrecision(4))}</text></g>)}
        <line x1={40} y1={152} x2={350} y2={152} className="native-chart-akse" />
        {shown.filter((_, j) => j % Math.ceil(shown.length / 6) === 0 || j === shown.length - 1).map(i => <text key={i} x={g.x(i)} y={169} className="native-chart-akse-tekst" textAnchor="middle">{chartLabel(spec, i).slice(0, 14)}</text>)}
      </>}
      {spec.kind === 'bar' ? g.bars.map(b => {
        const slot = spec.mode === 'stacked' ? 0 : visible.slice(0, b.series).filter(Boolean).length
        const width = groupWidth / (spec.mode === 'stacked' ? 1 : Math.max(1, active))
        return <rect key={`${b.series}:${b.index}`} className={`native-chart-soejle native-chart-serie-${b.series}`} x={g.x(b.index) - groupWidth / 2 + slot * width} y={g.y(Math.max(b.from, b.to))} width={width * .9} height={Math.abs(g.y(b.to) - g.y(b.from))}><title>{spec.series[b.series]!.name}: {value(spec.series[b.series]!.values[b.index])} ({chartLabel(spec, b.index)})</title></rect>
      }) : spec.kind === 'pie' ? visible[0] && spec.series[0]!.values.map((v, i) => {
        const a = angle; angle += (v ?? 0) / total * Math.PI * 2
        if (!v) return null
        if (v === total) return <circle key={i} cx={180} cy={82} r={70} className={`native-chart-soejle native-chart-serie-${i % 4}`}><title>{chartLabel(spec, i)}: {value(v)}</title></circle>
        return <path key={i} className={`native-chart-soejle native-chart-serie-${i % 4}`} d={`M180,82 L${180 + Math.cos(a) * 70},${82 + Math.sin(a) * 70} A70,70 0 ${angle - a > Math.PI ? 1 : 0} 1 ${180 + Math.cos(angle) * 70},${82 + Math.sin(angle) * 70} Z`}><title>{chartLabel(spec, i)}: {value(v)}</title></path>
      }) : spec.series.map((s, si) => {
        if (!visible[si]) return null
        const segments: string[][] = [[]]
        shown.forEach(i => { const v = s.values[i]; if (v == null) { segments.push([]); return }; segments[segments.length - 1]!.push(`${g.x(i)},${g.y(v)}`) })
        return <g key={si}>
          {spec.kind === 'line' && segments.filter(p => p.length).map((p, i) => <polyline key={i} className={`native-chart-linje native-chart-serie-${si}`} fill="none" points={p.join(' ')} />)}
          {shown.map(i => s.values[i] == null ? null : <circle key={i} cx={g.x(i)} cy={g.y(s.values[i]!)} r={2.8} className={`native-chart-punkt native-chart-serie-${si}`}><title>{s.name}: {value(s.values[i])} ({chartLabel(spec, i)})</title></circle>)}
        </g>
      })}
    </svg>
    {(unit || spec.xAxis?.unit) && <p>{spec.xAxis?.unit && `X: ${spec.xAxis.unit}. `}{unit && `Y: ${spec.yAxis?.unit}`}</p>}
    <div className="native-chart-forklaring">{spec.series.map((s, i) => <button type="button" key={keys[i]} aria-pressed={visible[i]} className={`native-chart-noegle native-chart-serie-${i}`} onClick={() => setHidden(old => old.includes(keys[i]!) ? old.filter(k => k !== keys[i]) : [...old, keys[i]!])}>{s.name || `Serie ${i + 1}`}</button>)}</div>
    {spec.kind !== 'pie' && n > 2 && <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
      <label>Fra punkt<input aria-label="Fra punkt" type="range" min={0} max={n - 2} value={start} onChange={e => setRange([Number(e.target.value), Math.max(Number(e.target.value) + 1, end)])} /></label>
      <label>Til punkt<input aria-label="Til punkt" type="range" min={start + 1} max={n - 1} value={end} onChange={e => setRange([start, Number(e.target.value)])} /></label>
      <button type="button" onClick={() => setRange(null)}>Nulstil zoom</button>
    </div>}
    <label>Punktdetaljer <select aria-label="Punktdetaljer" value={point} onChange={e => setDetail(Number(e.target.value))}>{indexes.map(i => <option key={i} value={i}>{chartLabel(spec, i)}</option>)}</select></label>
    <p role="status">{chartLabel(spec, point)} — {spec.series.map((s, i) => `${s.name || `Serie ${i + 1}`}: ${value(s.values[point])}`).join('; ')}</p>
    {spec.referenceBands?.map((b, i) => <p key={i}>{b.label || 'Referenceområde'}: {value(b.from)}–{value(b.to)}</p>)}
    <details open><summary>Datatabel (alle serier)</summary><div style={{ overflowX: 'auto' }}><table><caption>{spec.title || 'Grafdata'}{unit}</caption><thead><tr><th scope="col">X{spec.xAxis?.unit ? ` (${spec.xAxis.unit})` : ''}</th>{spec.series.map((s, i) => <th scope="col" key={i}>{s.name || `Serie ${i + 1}`}</th>)}</tr></thead><tbody>{indexes.map(i => <tr key={i}><th scope="row">{chartLabel(spec, i)}</th>{spec.series.map((s, si) => <td key={si}>{value(s.values[i])}</td>)}</tr>)}</tbody></table></div></details>
  </section>
}
