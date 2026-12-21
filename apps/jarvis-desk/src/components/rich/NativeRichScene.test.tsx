/**
 * `scene` under INTERAKTION — ikke kun ved initialisering (2/12-2026).
 *
 * De tolv Python-tests måler guarden og normaliseringen. De beviser ikke at
 * geometrien faktisk reagerer på en brugerinteraktion, og det var præcis
 * Bjørns indvending: en gyldig initialtilstand er ikke bevis for en gyldig
 * reaktiv tilstand.
 *
 * Testene her ændrer sliderens værdi og måler de RENDEREDE SVG-attributter før
 * og efter. De måler også de to fejlklasser i den dynamiske politik:
 *
 *   - et udtryk der regner, men sprænger rammen → klemt + `data-justeret`
 *   - et udtryk der ikke kan regnes           → elementet tegnes ikke + note
 *
 * Guarden ville have afvist begge ved byggetid (den sampler hele slidernes
 * rum). Klienten skal alligevel være sikker: guarden er ikke i vejen for en
 * flade der allerede ligger i databasen fra en ældre version.
 */
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render } from '@testing-library/react'

// Klientloggen skriver til disk/IPC. Den er ikke emnet her.
vi.mock('../../lib/fladeLog', () => ({ logFlade: () => undefined }))

import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'

const SPEC = {
  type: 'scene',
  title: 'Energi i huset',
  fields: [{ kind: 'slider', bind: 'effekt', label: 'Effekt', min: 0, max: 100, step: 5, value: 40 }],
  elements: [
    { kind: 'rect', x: 10, y: 60, w: '{effekt * 0.8}', h: '{effekt / 2}', hue: '{200 + effekt}', opacity: '{0.3 + effekt / 150}' },
    { kind: 'circle', x: '{90 - effekt * 0.6}', y: 20, r: '{effekt / 12}' },
    { kind: 'text', x: 10, y: 10, label: 'Effekt: {effekt} W — {effekt * 3.6} kJ/t', r: 6 },
  ],
}

function vis(spec: unknown = SPEC) {
  return render(
    <FladeKontrolContext.Provider value={true}>
      <NativeRichBlock code={JSON.stringify(spec)} />
    </FladeKontrolContext.Provider>,
  )
}

const tal = (v: string | null): number => Number(v)

describe('scene reagerer på interaktion', () => {
  it('initialtilstanden projicerer én state til tekst, geometri, farve og transparens', () => {
    const { container } = vis()
    const rect = container.querySelector('.native-scene-flade rect')!
    expect(tal(rect.getAttribute('width'))).toBeCloseTo(32, 5)
    expect(tal(rect.getAttribute('height'))).toBeCloseTo(20, 5)
    expect(rect.getAttribute('fill')).toBe('hsl(240, 70%, 55%)')
    expect(tal(rect.getAttribute('opacity'))).toBeCloseTo(0.3 + 40 / 150, 5)
    expect(container.querySelector('.native-scene-flade text')!.textContent).toBe('Effekt: 40 W — 144 kJ/t')
    expect(tal(container.querySelector('.native-scene-flade circle')!.getAttribute('cx'))).toBeCloseTo(66, 5)
    expect(tal(container.querySelector('.native-scene-flade circle')!.getAttribute('r'))).toBeCloseTo(40 / 12, 5)
  })

  it('slideren flytter ALLE fire projektioner samtidigt', () => {
    const { container } = vis()
    const input = container.querySelector('input[type="range"]')!
    fireEvent.change(input, { target: { value: '100' } })

    const rect = container.querySelector('.native-scene-flade rect')!
    expect(tal(rect.getAttribute('width'))).toBeCloseTo(80, 5)
    expect(tal(rect.getAttribute('height'))).toBeCloseTo(50, 5)
    expect(rect.getAttribute('fill')).toBe('hsl(300, 70%, 55%)')
    expect(tal(rect.getAttribute('opacity'))).toBeCloseTo(0.3 + 100 / 150, 5)
    expect(container.querySelector('.native-scene-flade text')!.textContent).toBe('Effekt: 100 W — 360 kJ/t')
    expect(tal(container.querySelector('.native-scene-flade circle')!.getAttribute('cx'))).toBeCloseTo(30, 5)
  })

  it('bevarer elementets DOM-identitet gennem interaktionen', () => {
    const { container } = vis()
    const foer = container.querySelector('.native-scene-flade rect')!
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: '100' } })
    const efter = container.querySelector('.native-scene-flade rect')!
    // Samme node: en ny node ville tabe fokus, animation og lokal tilstand.
    expect(efter).toBe(foer)
    expect(tal(efter.getAttribute('width'))).toBeCloseTo(80, 5)
  })

  it('en værdi der sprænger rammen klemt ind — og klemningen er synlig', () => {
    // Guarden afviser denne ved byggetid; klienten skal stadig være sikker.
    const { container } = vis({
      ...SPEC,
      elements: [{ kind: 'rect', x: 10, y: 10, w: '{effekt * 2}', h: 5, hue: '{200 + effekt * 3}' }],
    })
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: '100' } })
    const rect = container.querySelector('.native-scene-flade rect')!
    expect(tal(rect.getAttribute('width'))).toBe(100)
    expect(rect.getAttribute('fill')).toBe('hsl(360, 70%, 55%)')
    expect(rect.getAttribute('data-justeret')).toContain('w')
    expect(container.textContent).toContain('Klemt til rammen')
  })

  it('et udtryk der ikke kan regnes tegnes IKKE — og fladen siger hvorfor', () => {
    const { container } = vis({
      ...SPEC,
      elements: [
        { kind: 'rect', x: 10, y: 10, w: 5, h: 5 },
        { kind: 'circle', x: 20, y: 20, r: '{10 / (effekt - 100) + 50}' },
      ],
    })
    expect(container.querySelector('.native-scene-flade circle')).not.toBeNull()
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: '100' } })
    // Den gode form bliver stående; kun den der fejler, forsvinder.
    expect(container.querySelector('.native-scene-flade rect')).not.toBeNull()
    expect(container.querySelector('.native-scene-flade circle')).toBeNull()
    expect(container.textContent).toContain('kan ikke beregnes')
    expect(container.textContent).toContain('r (element 2)')
  })

  it('kode mode ser scenen MED håndtaget — samme flade som i chat', () => {
    // Bjørn 2/12-2026: «vis slideren i code mode også — du skal kunne tegne
    // som du gjorde i chat mode». Gaten er væk fra scene-grenen helt.
    // Testen måler også at håndtaget VIRKER her: et synligt men dødt håndtag
    // ville være den samme tavse fallback som en tom beholder.
    const { container } = render(<NativeRichBlock code={JSON.stringify(SPEC)} />)
    expect(container.querySelector('svg.native-scene-flade')).not.toBeNull()
    const slider = container.querySelector('input[type="range"]') as HTMLInputElement
    expect(slider).not.toBeNull()
    expect(slider.value).toBe('40')
    const foer = Number(container.querySelector('.native-scene-flade rect')!.getAttribute('width'))
    fireEvent.change(slider, { target: { value: '100' } })
    const efter = Number(container.querySelector('.native-scene-flade rect')!.getAttribute('width'))
    expect(efter).toBeCloseTo(80, 5)
    expect(efter).toBeGreaterThan(foer)
    expect(container.querySelector('.native-scene-flade text')!.textContent).toBe('Effekt: 100 W — 360 kJ/t')
  })
})

// --- Anden skive (4/12-2026): streg/fyld, transform, polygon -------------------
// Guarden (tests/test_flade_scene_geometri.py) er kontrakten; her måles at
// klienten tegner de nøgler guarden validerer, og at den ikke opfinder noget.
describe('scene: streg, fyld, transform og polygon', () => {
  const ET = (el: Record<string, unknown>) => ({ ...SPEC, elements: [el] })
  const slaa = (container: HTMLElement, v: string) =>
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: v } })

  it('gamle scener renderer uden nye attributter (ingen stroke/transform)', () => {
    const { container } = vis()
    for (const n of container.querySelectorAll('.native-scene-flade rect, .native-scene-flade circle, .native-scene-flade text')) {
      expect(n.hasAttribute('transform')).toBe(false)
      expect(n.hasAttribute('stroke')).toBe(false)
      expect(n.hasAttribute('stroke-width')).toBe(false)
    }
  })

  it('linjens stregbredde er 0.8 som før og styres af stroke', () => {
    const { container } = vis(ET({ kind: 'line', x: 10, y: 10, w: 20, h: 0 }))
    expect(container.querySelector('.native-scene-flade line')!.getAttribute('stroke-width')).toBe('0.8')
    const ny = vis(ET({ kind: 'line', x: 10, y: 10, w: 20, h: 0, stroke: '{effekt / 20}' }))
    expect(tal(ny.container.querySelector('.native-scene-flade line')!.getAttribute('stroke-width'))).toBeCloseTo(2, 5)
    slaa(ny.container, '100')
    expect(tal(ny.container.querySelector('.native-scene-flade line')!.getAttribute('stroke-width'))).toBeCloseTo(5, 5)
  })

  it('fill: none giver en kontur med stroke i elementets farve (default 0.8)', () => {
    const { container } = vis(ET({ kind: 'circle', x: 50, y: 50, r: 10, hue: 100, fill: 'none' }))
    const c = container.querySelector('.native-scene-flade circle')!
    expect(c.getAttribute('fill')).toBe('none')
    expect(c.getAttribute('stroke')).toBe('hsl(100, 70%, 55%)')
    expect(c.getAttribute('stroke-width')).toBe('0.8')
  })

  it('rotation drejer om centrum og følger slideren — samme DOM-node', () => {
    const { container } = vis(ET({ kind: 'rect', x: 10, y: 20, w: 20, h: 10, rotation: '{effekt}' }))
    const foer = container.querySelector('.native-scene-flade rect')!
    expect(foer.getAttribute('transform')).toBe('translate(20 25) rotate(40) scale(1) translate(-20 -25)')
    slaa(container, '90')
    const efter = container.querySelector('.native-scene-flade rect')!
    expect(efter).toBe(foer)
    expect(efter.getAttribute('transform')).toContain('rotate(90)')
  })

  it('scale tegnes og polygon drejes om gennemsnittet af sine punkter', () => {
    const { container } = vis(ET({
      kind: 'polygon', points: [[10, 10], [30, 10], [20, '{effekt / 2}']], scale: 2, rotation: 15,
    }))
    const p = container.querySelector('.native-scene-flade polygon')!
    expect(p.getAttribute('points')).toBe('10,10 30,10 20,20')
    expect(p.getAttribute('transform')).toBe('translate(20 13.333333333333334) rotate(15) scale(2) translate(-20 -13.333333333333334)')
    slaa(container, '60')
    expect(container.querySelector('.native-scene-flade polygon')!.getAttribute('points')).toBe('10,10 30,10 20,30')
  })

  // (a) klienten er backstop for det guarden afviser ved byggetid
  it('(a) stroke/rotation/punkt uden for interval klemmes og meldes synligt', () => {
    const { container } = vis(ET({
      kind: 'polygon', points: [[10, 10], ['{effekt * 2}', 10], [20, 20]], stroke: '{effekt}', rotation: '{effekt * 10}',
    }))
    slaa(container, '100')
    const p = container.querySelector('.native-scene-flade polygon')!
    expect(p.getAttribute('points')).toBe('10,10 100,10 20,20')
    expect(p.getAttribute('stroke-width')).toBe('10')
    expect(p.getAttribute('data-justeret')).toContain('stroke')
    expect(p.getAttribute('data-justeret')).toContain('rotation')
    expect(p.getAttribute('data-justeret')).toContain('points[1].x')
    expect(container.textContent).toContain('Klemt til rammen')
  })

  // (b)
  it('(b) element med ikke-regnebar ny nøgle tegnes ikke og forklarer hvorfor', () => {
    const { container } = vis({
      ...SPEC,
      elements: [
        { kind: 'rect', x: 1, y: 1, w: 5, h: 5 },
        { kind: 'rect', x: 1, y: 1, w: 5, h: 5, rotation: '{10 / (effekt - 100)}' },
        { kind: 'polygon', points: [[1, 1], [5, 1], ['{ukendt}', 5]] },
      ],
    })
    expect(container.querySelectorAll('.native-scene-flade rect').length).toBe(2)
    expect(container.querySelector('.native-scene-flade polygon')).toBeNull()
    expect(container.textContent).toContain('points[2].x (element 3)')
    slaa(container, '100')
    expect(container.querySelectorAll('.native-scene-flade rect').length).toBe(1)
    expect(container.textContent).toContain('rotation (element 2)')
  })

  // (c)
  it('(c) ukendt kind (også group) og polygon med under tre punkter tegnes ikke', () => {
    const { container } = vis({
      ...SPEC,
      elements: [
        { kind: 'rect', x: 1, y: 1, w: 5, h: 5 },
        { kind: 'group', children: [{ kind: 'rect', x: 1, y: 1, w: 5, h: 5 }] },
        { kind: 'polygon', points: [[1, 1], [5, 5]] },
      ],
    })
    expect(container.querySelectorAll('.native-scene-flade rect').length).toBe(1)
    expect(container.querySelector('.native-scene-flade polygon')).toBeNull()
  })

  it('bevarer key={i}: et fejlet element før en nabo flytter ikke naboens node', () => {
    const { container } = vis({
      ...SPEC,
      elements: [
        { kind: 'rect', x: 1, y: 1, w: 5, h: 5, rotation: '{10 / (effekt - 100)}' },
        { kind: 'circle', x: 50, y: 50, r: 5, rotation: '{effekt}' },
      ],
    })
    const foer = container.querySelector('.native-scene-flade circle')!
    slaa(container, '100')
    expect(container.querySelector('.native-scene-flade circle')).toBe(foer)
  })
})

