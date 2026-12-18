// Scenarie 67 (acceptmatrix): «typed action failure updates same originating
// surface». Hver test udløser en TYPET fejl (kode fra FladeUdfald) og måler at
// fejlteksten dukker op på den flade der satte handlingen i gang — og ikke på
// en søsterflade.
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import { beskrivUdfald } from '../../lib/fladeHandling'

const valgkort = (titel: string, label: string) => JSON.stringify({
  type: 'choices', title: titel, options: [{ label, prompt: 'gør det' }],
})
const toolKort = (titel: string, label: string) => JSON.stringify({
  type: 'tool', title: titel, tool: 'weather', arguments: {}, label,
})
const deferredMed = (run: (r: any) => Promise<any>) => ({
  accountId: '', conversationId: 'chat-1', sourceMessageId: 'msg-1', run,
})

describe('scenarie 67 — typet handlingsfejl opdaterer den oprindelige flade', () => {
  it.each([
    ['component_unavailable'], ['empty_action'], ['tool_failed'],
    ['invalid_tool_result'], ['stale_revision'], ['unknown_outcome'], ['outcome_unknown'],
  ] as const)('valgkort: fejlkode %s vises som note INDE i det oprindelige kort', (kode) => {
    const send = vi.fn(() => ({ status: 'failed' as const, kode, besked: '', retryable: false }))
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={valgkort('Vælg', 'Fortsæt')} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    const kort = screen.getByRole('region', { name: 'Vælg' })
    expect(within(kort).queryByRole('note')).toBeNull()
    fireEvent.click(within(kort).getByRole('button', { name: 'Fortsæt' }))
    const forventet = beskrivUdfald({ status: 'failed', kode, besked: '', retryable: false })
    expect(forventet).not.toBe('')
    expect(within(kort).getByRole('note')).toHaveTextContent(forventet)
  })

  it('valgkort: en kastet undtagelse bliver til typet tool_failed på samme kort', () => {
    const send = vi.fn(() => { throw new Error('boom') })
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={valgkort('Vælg', 'Fortsæt')} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Fortsæt' }))
    expect(screen.getByRole('note')).toHaveTextContent('kunne ikke sende')
  })

  it('valgkort: fejlen rammer kun det kort der blev trykket på, og fjernes ved senere succes', () => {
    let ok = false
    const send = vi.fn(() => ok
      ? { status: 'delivered' as const, retryable: false as const }
      : { status: 'failed' as const, kode: 'tool_failed' as const, besked: '', retryable: true })
    render(<FladeKontrolContext.Provider value><WidgetPrompt.Provider value={send}>
      <NativeRichBlock code={valgkort('Kort A', 'A-knap')} />
      <NativeRichBlock code={valgkort('Kort B', 'B-knap')} />
    </WidgetPrompt.Provider></FladeKontrolContext.Provider>)
    const a = screen.getByRole('region', { name: 'Kort A' })
    const b = screen.getByRole('region', { name: 'Kort B' })
    fireEvent.click(within(a).getByRole('button', { name: 'A-knap' }))
    expect(within(a).getByRole('note')).toHaveTextContent('kunne ikke sende')
    expect(within(b).queryByRole('note')).toBeNull()
    ok = true
    fireEvent.click(within(a).getByRole('button', { name: 'A-knap' }))
    expect(within(a).queryByRole('note')).toBeNull()
  })

  it('tool-kort: typet failed-udfald vises på det oprindelige kort, med Prøv igen når retryable', async () => {
    const run = vi.fn(async (r) => ({
      status: 'failed' as const, kode: 'tool_failed' as const, besked: 'netværk', retryable: true, address: r.address,
    }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={deferredMed(run)}>
      <NativeRichBlock code={toolKort('Vejret', 'Hent')} />
    </FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    const kort = screen.getByRole('region', { name: 'Vejret' })
    fireEvent.click(within(kort).getByRole('button', { name: 'Hent' }))
    expect(await within(kort).findByRole('note')).toHaveTextContent('kunne ikke sende')
    expect(within(kort).getByRole('button', { name: 'Prøv igen' })).toBeEnabled()
  })

  it('tool-kort: stale_revision (ikke retryable) viser fejl og INGEN Prøv igen; revisionen følger serveren', async () => {
    const run = vi.fn(async (r) => ({
      status: 'failed' as const, kode: 'stale_revision' as const, besked: '', retryable: false,
      address: { ...r.address, contentRevision: 7 },
    }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={deferredMed(run)}>
      <NativeRichBlock code={toolKort('Vejret', 'Hent')} />
    </FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    const kort = screen.getByRole('region', { name: 'Vejret' })
    fireEvent.click(within(kort).getByRole('button', { name: 'Hent' }))
    expect(await within(kort).findByRole('note')).toHaveTextContent('kan allerede være udført')
    expect(within(kort).queryByRole('button', { name: 'Prøv igen' })).toBeNull()
    fireEvent.click(within(kort).getByRole('button', { name: 'Hent' }))
    await within(kort).findByRole('note')
    expect(run.mock.calls[1]?.[0].address.contentRevision).toBe(7)
  })

  it('tool-kort: Prøv igen der lykkes rydder fejlen og viser resultatet på samme kort', async () => {
    const run = vi.fn()
      .mockImplementationOnce(async (r) => ({ status: 'failed', kode: 'tool_failed', besked: '', retryable: true, address: r.address }))
      .mockImplementationOnce(async (r) => ({ status: 'delivered', retryable: false, result: 'Sol', address: r.address }))
    render(<FladeKontrolContext.Provider value><FladeDeferredTurnContext.Provider value={deferredMed(run)}>
      <NativeRichBlock code={toolKort('Vejret', 'Hent')} />
    </FladeDeferredTurnContext.Provider></FladeKontrolContext.Provider>)
    const kort = screen.getByRole('region', { name: 'Vejret' })
    fireEvent.click(within(kort).getByRole('button', { name: 'Hent' }))
    fireEvent.click(await within(kort).findByRole('button', { name: 'Prøv igen' }))
    expect(await within(kort).findByText('Sol')).toBeInTheDocument()
    expect(within(kort).queryByRole('note')).toBeNull()
  })
})
