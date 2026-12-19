/**
 * `scene` på mobil — anden skive (4/12-2026): streg/fyld, transform, polygon.
 *
 * Mobilen ER bygget til denne udvidelse (ingen kendt degradering). Kontrakten er
 * guarden (`core/services/jarvis_ui_guard.py`); testene her måler at telefonen
 * kender PRÆCIS de nøgler guarden validerer, og at den ikke tegner noget
 * guarden ville afvise. Paritetsvagten nederst fejler hvis nogen udvider den ene
 * klient og glemmer den anden.
 */
import { readFileSync } from 'fs'
import { join } from 'path'
import { fireEvent, render, screen } from '@testing-library/react-native'
import { NativeRichBlock, parseNativeRichSpec } from './NativeRichBlock'

const SPEC = (el: Record<string, unknown>[]) => JSON.stringify({
  type: 'scene', title: 'T',
  fields: [{ kind: 'slider', bind: 'effekt', label: 'Effekt', min: 0, max: 100, step: 50, value: 50 }],
  elements: el,
})

describe('scene (mobil): normalisering', () => {
  it('beholder de nye nøgler og gamle scener uden dem får tomme værdier', () => {
    const s = parseNativeRichSpec(SPEC([
      { kind: 'rect', x: 1, y: 1, w: 2, h: 2 },
      { kind: 'polygon', points: [[1, 1], [5, 1], [3, '{effekt / 2}']], stroke: 2, fill: 'none', rotation: 30, scale: '{1 + effekt / 100}' },
    ]))
    expect(s?.type).toBe('scene')
    if (s?.type !== 'scene') return
    expect(s.elements[0]).toMatchObject({ stroke: '', fill: '', rotation: '', scale: '', points: [] })
    expect(s.elements[1]).toMatchObject({
      kind: 'polygon', stroke: '2', fill: 'none', rotation: '30', scale: '{1 + effekt / 100}',
      points: [['1', '1'], ['5', '1'], ['3', '{effekt / 2}']],
    })
  })

  it('(c) ukendt kind og polygon med under tre punkter afvises', () => {
    const s = parseNativeRichSpec(SPEC([
      { kind: 'rect', x: 1, y: 1, w: 2, h: 2 },
      { kind: 'group', children: [] },
      { kind: 'path', d: 'M0 0' },
      { kind: 'polygon', points: [[1, 1], [2, 2]] },
    ]))
    expect(s?.type === 'scene' && s.elements.map((e) => e.kind)).toEqual(['rect'])
  })

  it('ugyldig fill bliver til tom (= solid) i klienten; guarden afviser den', () => {
    const s = parseNativeRichSpec(SPEC([{ kind: 'rect', x: 1, y: 1, w: 2, h: 2, fill: 'red' }]))
    expect(s?.type === 'scene' && s.elements[0]?.fill).toBe('')
  })
})

describe('scene (mobil): render', () => {
  it('tegner polygon med transform om punkternes gennemsnit og stroke', async () => {
    await render(<NativeRichBlock code={SPEC([
      { kind: 'polygon', points: [[10, 10], [30, 10], [20, '{effekt / 2}']], rotation: 15, stroke: 3, fill: 'none' },
    ])} />)
    expect(JSON.stringify(screen.toJSON())).toContain('10,10 30,10 20,25')
  })

  it('(b) element der ikke kan regnes tegnes ikke og forklarer hvorfor', async () => {
    await render(<NativeRichBlock code={SPEC([
      { kind: 'rect', x: 1, y: 1, w: 5, h: 5, rotation: '{10 / (effekt - 50)}' },
    ])} />)
    expect(screen.getByText(/kan ikke beregnes/)).toBeTruthy()
    expect(screen.getByText(/rotation \(element 1\)/)).toBeTruthy()
  })

  it('(a) rotation over intervallet klemmes og meldes', async () => {
    await render(<NativeRichBlock code={SPEC([
      { kind: 'rect', x: 1, y: 1, w: 5, h: 5, rotation: '{effekt * 10}' },
    ])} />)
    expect(screen.getByText(/Klemt til rammen: element 1: rotation/)).toBeTruthy()
    fireEvent.press(screen.getAllByRole('adjustable')[0]!)
  })
})

describe('scene: paritet mellem desk og mobil', () => {
  const kilde = (rel: string) => readFileSync(join(__dirname, rel), 'utf8')
  const desk = kilde('../../../jarvis-desk/src/components/rich/NativeRichBlock.tsx')
  const mobil = kilde('./NativeRichBlock.tsx')
  // Reglerne bor i jarvis_ui_scene.py; guarden re-eksporterer dem. Pariteten
  // gælder valideringen, uanset hvilken af de to filer der bærer teksten.
  const guard = ['jarvis_ui_guard.py', 'jarvis_ui_scene.py']
    .map((fil) => readFileSync(join(__dirname, '../../../../core/services', fil), 'utf8'))
    .join('\n')

  it.each(['stroke', 'fill', 'rotation', 'scale', 'points', "'polygon'"])(
    'begge klienter OG guarden kender %s', (noegle) => {
      const g = noegle.replace(/'/g, '')
      expect(desk).toContain(noegle)
      expect(mobil).toContain(noegle)
      expect(guard).toContain(g === 'polygon' ? '"polygon"' : `"${g}"`)
    })

  it('begge klienter bruger samme intervaller som guarden', () => {
    for (const kode of [desk, mobil]) {
      expect(kode).toContain('laes(el.stroke, 0.1, 10')
      expect(kode).toContain('laes(el.rotation, -360, 360')
      expect(kode).toContain('laes(el.scale, 0.1, 4')
    }
    expect(guard).toContain('("stroke", 0.1, 10.0)')
    expect(guard).toContain('("rotation", -360.0, 360.0)')
    expect(guard).toContain('("scale", 0.1, 4.0)')
  })

  it('bevarer key={i} i begge klienter', () => {
    expect(mobil).toMatch(/<Polygon key=\{i\}/)
    expect(desk).toMatch(/<polygon key=\{i\}/)
  })

  it('group er IKKE bygget i nogen af dem (bevidst: gruppering er ikke leveret)', () => {
    expect(desk).not.toMatch(/art !== 'group'|kind === 'group'/)
    expect(mobil).not.toMatch(/art !== 'group'|kind === 'group'/)
  })
})
