// Acceptkrav 74 (Desk/PWA-paritet) — Desk-siden af den delte fixtur, og
// acceptkrav 71 for de tre typer lukning-d6 udelod (tool, html, scene).
// Mobilsiden: apps/mobile/src/components/NativeRichBlock.paritet.test.tsx.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'
import fixtur from './fladeParitet.fixtur.json'

vi.mock('../../lib/api', () => ({ apiFetch: vi.fn() }))
vi.mock('../../lib/fladeLog', () => ({ logFlade: () => undefined }))
afterEach(cleanup)

const FIXTUR = fixtur as Record<string, { spec: { title?: string }; tokens: string[] }>

const vis = (spec: unknown) => render(
  <FladeKontrolContext.Provider value>
    <WidgetPrompt.Provider value={vi.fn()}>
      <NativeRichBlock code={JSON.stringify(spec)} />
    </WidgetPrompt.Provider>
  </FladeKontrolContext.Provider>,
)

describe('74: Desk mod mobil — samme fixtur, samme synlige indhold og rodnavn', () => {
  it.each(Object.keys(FIXTUR))('%s: alle fixtur-tokens synlige og rod navngivet med titlen', (type) => {
    const { spec, tokens } = FIXTUR[type]!
    const { container } = vis(spec)
    const tekst = (container.textContent ?? '') + '\n' +
      Array.from(container.querySelectorAll('[aria-label]')).map((e) => e.getAttribute('aria-label')).join('\n')
    for (const t of tokens) expect(tekst).toContain(t)
    if (spec.title) expect(container.querySelector(`[aria-label="${spec.title}"]`)).not.toBeNull()
  })
})

describe('71: de tre typer lukning-d6 udeladt — tool, html, scene', () => {
  it('tool: navngivet rod og knap med navn, ingen positiv tabindex', () => {
    const { container } = vis({ type: 'tool', title: 'Kør rapport', label: 'Kør', tool: 'rapport.koer', arguments: {} })
    expect(container.querySelector('[aria-label="Kør rapport"]')).not.toBeNull()
    const knapper = Array.from(container.querySelectorAll('button'))
    expect(knapper.length).toBeGreaterThan(0)
    for (const k of knapper) expect((k.getAttribute('aria-label') || k.textContent || '').trim()).toBeTruthy()
    for (const el of Array.from(container.querySelectorAll('[tabindex]'))) expect(Number(el.getAttribute('tabindex'))).toBeLessThanOrEqual(0)
  })

  it('html: ingen iframe at fange fokus i; titlen og en role=status-tilstand er tilgængelige', () => {
    const { container } = vis({ type: 'html', title: 'Rapport', html: '<p>x</p>' })
    expect(container.querySelector('iframe')).toBeNull()
    expect(screen.getByRole('status').textContent).toMatch(/utilgængelig/)
    expect(container.textContent).toContain('Rapport')
  })

  it('scene: slider har navn og værdi, SVG er navngivet/skjult korrekt, ingen positiv tabindex', () => {
    const { container } = vis({
      type: 'scene', title: 'Energi', fields: [{ kind: 'slider', bind: 'e', label: 'Effekt', min: 0, max: 100, step: 5, value: 40 }],
      elements: [{ kind: 'rect', x: 10, y: 60, w: '{e * 0.8}', h: '{e / 2}', hue: 200, opacity: 0.5 }, { kind: 'text', x: 10, y: 10, label: 'Effekt: {e} W', r: 6 }],
    })
    expect(container.querySelector('[aria-label="Energi"]')).not.toBeNull()
    const slider = screen.getByRole('slider', { name: /Effekt/ })
    expect(slider).toHaveValue('40') // native range-input: værdien læses af skærmlæseren fra elementet
    for (const svg of Array.from(container.querySelectorAll('svg'))) {
      expect(svg.getAttribute('role') === 'img' ? svg.getAttribute('aria-label') : svg.getAttribute('aria-hidden')).toBeTruthy()
    }
    for (const el of Array.from(container.querySelectorAll('[tabindex]'))) expect(Number(el.getAttribute('tabindex'))).toBeLessThanOrEqual(0)
  })
})
