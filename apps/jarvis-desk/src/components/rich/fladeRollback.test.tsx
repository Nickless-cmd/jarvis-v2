/**
 * G5: rollback skal ramme den VISTE flade — og en ventende debounce må ikke
 * bagefter overskrive rollback-revisionen.
 *
 * ## Hvorfor testen findes
 *
 * Et gem alene ændrer kun historikken. `FladeNode` holder sin egen state og en
 * 600 ms-debounce, og værktøjslinjen er dens SØSKENDE. Uden handtaget ville to
 * fejl være usynlige i alle andre tests:
 *
 *  1. Fladen ville blive stående på de gamle tal efter en rollback, fordi kun
 *     serveren fik den nye revision.
 *  2. En debounce der ventede da brugeren trykkede rollback ville fyre 600 ms
 *     senere og gemme de GAMLE tal oven på rollback-revisionen.
 *
 * Målt 9/12-2026: begge var ægte. Testen låser dem.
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

describe('rollback rammer den viste flade', () => {
  it('opdaterer slideren og lader IKKE en ventende debounce overskrive revisionen', async () => {
    // Tiden skal kunne avanceres manuelt (debouncen er 600 ms), men waitFor
    // skal stadig kunne køre — derfor shouldAdvanceTime.
    vi.useFakeTimers({ shouldAdvanceTime: true })

    apiFetch.mockImplementation(async (_cfg, sti, init) => {
      const metode = (init as { method?: string })?.method ?? 'GET'
      if (metode === 'POST') {
        return { flade_id: 'f', revision: 2, state: { antal: 20 }, created_at: '2026-12-09T00:00:00Z' }
      }
      if (String(sti).includes('/flade/revisioner')) {
        return {
          revisioner: [{ revision: 1, state: { antal: 20 }, created_at: '2026-12-09T00:00:00Z', foraelder: null }],
        }
      }
      return null // ingen gemt revision endnu
    })

    vis()
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    expect(screen.getByRole('slider')).toHaveValue('10')

    // 1. Brugeren flytter håndtaget — det starter en 600 ms-debounce.
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    expect(screen.getByRole('slider')).toHaveValue('55')

    // 2. Inden debouncen fyrer, åbner brugeren historikken og ruller tilbage.
    //    Historikken ligger nu i overflow-menuen (9/12-2026), så testen går
    //    samme vej som brugeren: åbn menuen, vælg «Vis historik».
    fireEvent.click(screen.getByRole('button', { name: 'Flere handlinger' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Vis historik' }))
    const rulTilbage = await screen.findByRole('button', { name: /Rul tilbage til revision 1/ })
    fireEvent.click(rulTilbage)

    // 3. Fladen skal vise revisionens tal — ikke de 55 brugeren lige satte.
    await waitFor(() => expect(screen.getByRole('slider')).toHaveValue('20'))

    // 4. Den ventende debounce må IKKE gemme de gamle tal oven på rollbacken.
    //    Havde handtaget ikke ryddet timeren, ville den fyre her og sende 55.
    await vi.advanceTimersByTimeAsync(2000)
    const poster = postKald()
    expect(poster).toHaveLength(1)
    expect((poster[0]?.[2] as { body: { state: Record<string, unknown> } }).body.state).toEqual({ antal: 20 })
  })
})
