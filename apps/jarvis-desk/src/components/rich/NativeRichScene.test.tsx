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
    const rect = container.querySelector('svg rect')!
    expect(tal(rect.getAttribute('width'))).toBeCloseTo(32, 5)
    expect(tal(rect.getAttribute('height'))).toBeCloseTo(20, 5)
    expect(rect.getAttribute('fill')).toBe('hsl(240, 70%, 55%)')
    expect(tal(rect.getAttribute('opacity'))).toBeCloseTo(0.3 + 40 / 150, 5)
    expect(container.querySelector('svg text')!.textContent).toBe('Effekt: 40 W — 144 kJ/t')
    expect(tal(container.querySelector('svg circle')!.getAttribute('cx'))).toBeCloseTo(66, 5)
    expect(tal(container.querySelector('svg circle')!.getAttribute('r'))).toBeCloseTo(40 / 12, 5)
  })

  it('slideren flytter ALLE fire projektioner samtidigt', () => {
    const { container } = vis()
    const input = container.querySelector('input[type="range"]')!
    fireEvent.change(input, { target: { value: '100' } })

    const rect = container.querySelector('svg rect')!
    expect(tal(rect.getAttribute('width'))).toBeCloseTo(80, 5)
    expect(tal(rect.getAttribute('height'))).toBeCloseTo(50, 5)
    expect(rect.getAttribute('fill')).toBe('hsl(300, 70%, 55%)')
    expect(tal(rect.getAttribute('opacity'))).toBeCloseTo(0.3 + 100 / 150, 5)
    expect(container.querySelector('svg text')!.textContent).toBe('Effekt: 100 W — 360 kJ/t')
    expect(tal(container.querySelector('svg circle')!.getAttribute('cx'))).toBeCloseTo(30, 5)
  })

  it('bevarer elementets DOM-identitet gennem interaktionen', () => {
    const { container } = vis()
    const foer = container.querySelector('svg rect')!
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: '100' } })
    const efter = container.querySelector('svg rect')!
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
    const rect = container.querySelector('svg rect')!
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
    expect(container.querySelector('svg circle')).not.toBeNull()
    fireEvent.change(container.querySelector('input[type="range"]')!, { target: { value: '100' } })
    // Den gode form bliver stående; kun den der fejler, forsvinder.
    expect(container.querySelector('svg rect')).not.toBeNull()
    expect(container.querySelector('svg circle')).toBeNull()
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
    const foer = Number(container.querySelector('svg rect')!.getAttribute('width'))
    fireEvent.change(slider, { target: { value: '100' } })
    const efter = Number(container.querySelector('svg rect')!.getAttribute('width'))
    expect(efter).toBeCloseTo(80, 5)
    expect(efter).toBeGreaterThan(foer)
    expect(container.querySelector('svg text')!.textContent).toBe('Effekt: 100 W — 360 kJ/t')
  })
})
