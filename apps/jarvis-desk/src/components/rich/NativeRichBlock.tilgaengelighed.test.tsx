// Scenarie 71 (acceptmatrix): keyboard/screenreader/focus for table, control,
// form og stats. jsdom + Testing Library måler rolle, tilgængeligt navn,
// fokusrækkefølge og tastaturbetjening. Det er IKKE en faktisk screenreader.
import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'

const chat = (spec: unknown, send = vi.fn()) => render(
  <FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
    <NativeRichBlock code={JSON.stringify(spec)} />
  </WidgetPrompt.Provider></FladeKontrolContext.Provider>,
)

describe('scenarie 71 — tastatur, rolle, navn og fokus', () => {
  it('table: region med navn, kolonneoverskrifter, Tab i kolonnerækkefølge, Enter/Space sorterer lokalt', async () => {
    const send = vi.fn()
    const user = userEvent.setup()
    chat({ type: 'table', title: 'Tal', columns: ['Navn', 'Tal'], rows: [['b', '10'], ['a', '9']] }, send)
    const region = screen.getByRole('region', { name: 'Tal' })
    expect(within(region).getByRole('table')).toBeInTheDocument()
    const heads = within(region).getAllByRole('columnheader')
    expect(heads.map((h) => h.textContent)).toEqual(['Navn', 'Tal'])
    const sorters = within(region).getAllByRole('button')
    expect(sorters.map((b) => b.textContent)).toEqual(['Navn', 'Tal'])
    await user.tab()
    expect(sorters[0]).toHaveFocus()
    await user.tab()
    expect(sorters[1]).toHaveFocus()
    // Tastatur-aktivering sorterer (tal som tal: 9 før 10) og bevarer fokus.
    await user.keyboard('{Enter}')
    expect(sorters[1]).toHaveFocus()
    const celler = () => within(region).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[1]?.textContent)
    expect(celler()).toEqual(['9', '10'])
    await user.keyboard(' ')
    expect(celler()).toEqual(['10', '9'])
    expect(sorters[1]).toHaveFocus()
    expect(send).not.toHaveBeenCalled()
  })

  it('control: slider har tilgængeligt navn, rækkevidde, nås med Tab, og værdien er en output', async () => {
    const user = userEvent.setup()
    chat({ type: 'control', title: 'Kapacitet', fields: [
      { kind: 'slider', bind: 'timer', label: 'Timer', min: 1, max: 24, step: 1, value: 8 },
      { kind: 'text', text: 'Du har valgt {timer} timer.' },
    ] })
    const region = screen.getByRole('region', { name: 'Kapacitet' })
    const slider = within(region).getByRole('slider', { name: /^Timer/ })
    expect(slider).toHaveAttribute('min', '1')
    expect(slider).toHaveAttribute('max', '24')
    expect(slider).toHaveValue('8')
    expect(within(region).getByRole('status')).toHaveTextContent('8')
    await user.tab()
    expect(slider).toHaveFocus()
    // Ingen skjulte ekstra tab-stop: næste Tab forlader fladen.
    await user.tab()
    expect(region.contains(document.activeElement)).toBe(false)
  })

  const formSpec = {
    type: 'form', title: 'Bestilling', fields: [
      { kind: 'slider', bind: 'antal', label: 'Antal', min: 1, max: 10, step: 1, value: 2 },
      { kind: 'select', bind: 'vej', label: 'Vej', options: ['Nesting', 'Katalog'], value: 'Nesting' },
      { kind: 'toggle', bind: 'kode', label: 'Rør code mode', value: false },
      { kind: 'text', text: 'Vej: {vej} — kode: {kode}' },
    ],
  }

  it('form: slider, select og toggle har rolle+navn og Tab-rækkefølge følger feltrækkefølgen', async () => {
    const user = userEvent.setup()
    chat(formSpec)
    const region = screen.getByRole('region', { name: 'Bestilling' })
    const slider = within(region).getByRole('slider', { name: /^Antal/ })
    const select = within(region).getByRole('combobox', { name: 'Vej' })
    const toggle = within(region).getByRole('checkbox', { name: 'Rør code mode' })
    await user.tab(); expect(slider).toHaveFocus()
    await user.tab(); expect(select).toHaveFocus()
    await user.tab(); expect(toggle).toHaveFocus()
    await user.tab(); expect(region.contains(document.activeElement)).toBe(false)
  })

  it('form: tastaturet ændrer toggle (Space) og select, og teksten følger lokalt', async () => {
    const send = vi.fn()
    const user = userEvent.setup()
    chat(formSpec, send)
    const toggle = screen.getByRole('checkbox', { name: 'Rør code mode' })
    expect(toggle).not.toBeChecked()
    toggle.focus()
    await user.keyboard(' ')
    expect(toggle).toBeChecked()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Vej' }), 'Katalog')
    expect(screen.getByText(/Vej: Katalog/)).toBeInTheDocument()
    expect(send).not.toHaveBeenCalled()
  })

  it('stats: navngiven region, dl-semantik (term/definition) og ingen falske tab-stop', async () => {
    const user = userEvent.setup()
    const { container } = chat({ type: 'stats', title: 'Nøgletal ugen', items: [
      { label: 'Fart', value: '42', detail: 'ms' }, { label: 'Fejl', value: '0' },
    ] })
    const region = screen.getByRole('region', { name: 'Nøgletal ugen' })
    const termer = Array.from(container.querySelectorAll('dt')).map((e) => e.textContent)
    const definitioner = Array.from(container.querySelectorAll('dd')).map((e) => e.textContent)
    expect(termer).toEqual(['Fart', 'Fejl'])
    expect(definitioner).toEqual(['42', '0'])
    expect(region.querySelectorAll('[tabindex], button, a, input, select')).toHaveLength(0)
    await user.tab()
    expect(region.contains(document.activeElement)).toBe(false)
  })
})
