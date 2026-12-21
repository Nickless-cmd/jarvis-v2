/**
 * Revisions-gemmet i NativeRichBlock: debounce, fuldt snapshot, ryddet timer
 * og synlig konflikt.
 *
 * Testen hed fladeRollback.test.tsx og gik gennem værktøjslinjens historik-menu
 * («Flere handlinger» → «Vis historik» → «Rul tilbage til revision 1»). Den
 * værktøjslinje (FladeVaerktoejer) blev fjernet fra NativeRichBlock i 64bc34ace
 * (tillæg: «Fjern kun den beskrevne gamle hovermenu»), så menuen og
 * rollback-knappen findes ikke længere. Handtaget i FladeRollbackContext er
 * stadig registreret af FladeNode, men uden nogen kalder. Testen måler derfor
 * det der stadig er wired: at en ændring gemmes som fuldt snapshot efter
 * debouncen, at en ventende debounce ryddes ved unmount, og at en 409 vises i
 * stedet for at blive slugt.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import {
  FladeApiContext,
  FladeKontrolContext,
  FladePraesentationContext,
  NativeRichBlock,
} from './NativeRichBlock'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ apiFetch }))

const config = { apiBaseUrl: 'http://x', authToken: 't' }

const FLADE = JSON.stringify({
  type: 'control',
  title: 'K',
  fields: [{ kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: 10 }],
})

function vis() {
  return render(
    <FladeApiContext.Provider value={config}>
      <FladeKontrolContext.Provider value>
        <FladePraesentationContext.Provider value={{ sessionId: 's1', beskedId: 'm1', instans: '0' }}>
          <NativeRichBlock code={FLADE} />
        </FladePraesentationContext.Provider>
      </FladeKontrolContext.Provider>
    </FladeApiContext.Provider>,
  )
}

const postKald = () =>
  apiFetch.mock.calls.filter((c) => (c[2] as { method?: string })?.method === 'POST')

afterEach(() => {
  apiFetch.mockReset()
  vi.useRealTimers()
})

describe('revisions-gem i NativeRichBlock', () => {
  it('gemmer et fuldt snapshot efter 600 ms-debouncen', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    apiFetch.mockImplementation(async (_cfg, _sti, init) => {
      const metode = (init as { method?: string })?.method ?? 'GET'
      if (metode === 'POST') {
        return { flade_id: 'f', revision: 2, state: { antal: 55 }, created_at: '2026-12-09T00:00:00Z' }
      }
      return null
    })

    vis()
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    expect(screen.getByRole('slider')).toHaveValue('10')

    // Ingen POST før debouncen — slideren er lokal state indtil da.
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    expect(screen.getByRole('slider')).toHaveValue('55')
    expect(postKald()).toHaveLength(0)

    await vi.advanceTimersByTimeAsync(700)
    const poster = postKald()
    expect(poster).toHaveLength(1)
    expect((poster[0]?.[2] as { body: { state: Record<string, unknown> } }).body.state).toEqual({ antal: 55 })
  })

  it('rydder en ventende debounce ved unmount — intet gem efter fladen er væk', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    apiFetch.mockImplementation(async (_cfg, _sti, init) => {
      const metode = (init as { method?: string })?.method ?? 'GET'
      if (metode === 'POST') {
        return { flade_id: 'f', revision: 2, state: { antal: 55 }, created_at: '2026-12-09T00:00:00Z' }
      }
      return null
    })

    const view = vis()
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    view.unmount()
    await vi.advanceTimersByTimeAsync(2000)
    expect(postKald()).toHaveLength(0)
  })

  it('viser en 409-konflikt i stedet for at skjule den', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    apiFetch.mockImplementation(async (_cfg, _sti, init) => {
      const metode = (init as { method?: string })?.method ?? 'GET'
      if (metode === 'POST') {
        const fejl = new Error('konflikt') as Error & { statusCode?: number }
        fejl.statusCode = 409
        throw fejl
      }
      return null
    })

    vis()
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    await vi.advanceTimersByTimeAsync(700)
    expect(await screen.findByText(/Ikke gemt — fladen er ændret et andet sted/)).toBeInTheDocument()
  })
})
