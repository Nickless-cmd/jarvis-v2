/**
 * Chart-skemaet er ensrettet (1/12-2026, d1c068858): serien hedder `values`,
 * x-aksen hedder `xLabels` — `points` og `labels` er aliaser.
 *
 * Testen findes fordi mobil-grenen i en periode KUN læste `labels`. Skrev man
 * den kanoniske form, faldt x-aksen tilbage til 1..n på telefonen mens den var
 * korrekt i desk. Det er samme fejlklasse som de to kopier ellers er ved at
 * glide fra hinanden med, så den låses her: begge navne skal virke, og
 * `xLabels` skal vinde når begge findes.
 */
import { parseNativeRichSpec } from './NativeRichBlock'

const flade = (raw: Record<string, unknown>) => JSON.stringify(raw)

function chartSpec(raw: Record<string, unknown>) {
  const spec = parseNativeRichSpec(flade({ type: 'chart', title: 'Temperatur', ...raw }))
  if (!spec || spec.type !== 'chart') throw new Error(`forventede en chart-flade, fik ${spec?.type ?? 'null'}`)
  return spec
}

const serie = { series: [{ name: 'GPU', values: [61, 64, 63] }] }

describe('chart — x-akse-labels', () => {
  it('læser den kanoniske xLabels', () => {
    const spec = chartSpec({ xLabels: ['man', 'tir', 'ons'], ...serie })
    expect(spec.labels).toEqual(['man', 'tir', 'ons'])
  })

  it('falder tilbage til aliaset labels', () => {
    const spec = chartSpec({ labels: ['man', 'tir', 'ons'], ...serie })
    expect(spec.labels).toEqual(['man', 'tir', 'ons'])
  })

  it('lader xLabels vinde når begge findes', () => {
    const spec = chartSpec({ xLabels: ['man', 'tir', 'ons'], labels: ['a', 'b', 'c'], ...serie })
    expect(spec.labels).toEqual(['man', 'tir', 'ons'])
  })

  it('giver en tom liste når ingen af dem findes — ikke 1..n som gæt', () => {
    const spec = chartSpec({ ...serie })
    expect(spec.labels).toEqual([])
  })
})

describe('chart — serie-aliaset points', () => {
  it('falder tilbage til aliaset points i serien', () => {
    const spec = chartSpec({ xLabels: ['man', 'tir'], series: [{ name: 'GPU', points: [61, 64] }] })
    expect(spec.series[0]?.values).toEqual([61, 64])
  })

  it('lader values vinde når begge findes', () => {
    const spec = chartSpec({ series: [{ name: 'GPU', values: [61, 64], points: [1, 2] }] })
    expect(spec.series[0]?.values).toEqual([61, 64])
  })
})

describe('maaling-over-tid — mindst to punkter', () => {
  it('kasserer fladen når ingen serie har mindst to punkter', () => {
    const spec = parseNativeRichSpec(flade({
      type: 'maaling-over-tid',
      title: 'Temperatur',
      series: [{ name: 'GPU', values: [61] }],
    }))

    expect(spec).toBeNull()
  })
})
