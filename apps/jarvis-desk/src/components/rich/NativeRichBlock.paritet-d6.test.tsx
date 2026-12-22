// Acceptkrav 74 (Desk/PWA-paritet) — Desk-siden af den delte fixtur, og
// acceptkrav 71 for de tre typer lukning-d6 udelod (tool, html, scene).
// Mobilsiden: apps/mobile/src/components/NativeRichBlock.paritet.test.tsx.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'
import fixtur from './fladeParitet.fixtur.json'
import { HELE_KATALOG } from '../../harness/fladeKatalog'
import userEvent from '@testing-library/user-event'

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

  it('html: sandboxet srcdoc-iframe uden allow-same-origin; titlen er tilgængelig', () => {
    const { container } = vis({ type: 'html', title: 'Rapport', html: '<p>x</p>' })
    const frame = container.querySelector('iframe')
    expect(frame).not.toBeNull()
    expect(frame!.getAttribute('sandbox')).toBe('allow-scripts')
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

describe('74: fælles Desk/web-komponent med alle 22 payloads', () => {
  it.each(Object.keys(HELE_KATALOG))('%s: samme prosa, kontrolværdier og semantik ved ny React-montering', (type) => {
    const spec = HELE_KATALOG[type]
    const snapshot = () => {
      const { container, unmount } = vis(spec)
      const text = container.textContent
      const semantic = Array.from(container.querySelectorAll('section,aside,blockquote,[role],button,input,select')).map(el => ({
        tag: el.tagName, role: el.getAttribute('role'), label: el.getAttribute('aria-label'),
        value: el instanceof HTMLInputElement || el instanceof HTMLSelectElement ? el.value : undefined,
      }))
      expect(text?.trim()).toBeTruthy()
      expect(semantic.length).toBeGreaterThan(0)
      unmount()
      return { text, semantic }
    }
    vi.stubGlobal('__WEB_BUILD__', false)
    const desk = snapshot()
    vi.stubGlobal('__WEB_BUILD__', true)
    try {
      expect(snapshot()).toEqual(desk)
    } finally {
      vi.unstubAllGlobals()
    }
  })
})

describe('71: tab-navigation mellem værktøj, fail-closed HTML og scene', () => {
  it('Tab og Shift+Tab når navngiven sceneslider og springer deaktiveret værktøj og HTML over', async () => {
    const user = userEvent.setup()
    render(<FladeKontrolContext.Provider value>
      <WidgetPrompt.Provider value={vi.fn()}>
        <NativeRichBlock code={JSON.stringify(HELE_KATALOG.tool)} />
        <NativeRichBlock code={JSON.stringify(HELE_KATALOG.html)} />
        <NativeRichBlock code={JSON.stringify(HELE_KATALOG.scene)} />
      </WidgetPrompt.Provider>
    </FladeKontrolContext.Provider>)
    const button = screen.getByRole('button', { name: /Kør/ })
    const slider = screen.getByRole('slider', { name: /Effekt/ })
    expect(button).toBeDisabled()
    const reached: Element[] = []
    for (let i = 0; i < 20; i++) {
      await user.tab()
      const active = document.activeElement!
      if (active === document.body) break
      reached.push(active)
      if (active === slider) break
    }
    expect(slider).toHaveFocus()
    expect(reached).not.toContain(button)
    expect(reached.every(el => !el.closest('[aria-label="Rapport"]'))).toBe(true)
    const previous = reached.at(-2)
    expect(previous).toBeTruthy()
    await user.tab({ shift: true })
    expect(previous).toHaveFocus()
    await user.tab()
    expect(slider).toHaveFocus()
    expect(within(screen.getByRole('region', { name: 'Rapport' })).getByRole('heading')).toHaveTextContent('Rapport')
  })
})
