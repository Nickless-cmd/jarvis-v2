/**
 * G5 lag 2: fladens forbindelse til revisionshistorikken.
 *
 * Beviser at en flade henter sin gemte revision ved render, at et håndtag
 * gemmer den tilbage, og at en flade UDEN config ikke rører netværket.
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

const kontrol = (felter: unknown[]) => JSON.stringify({ type: 'control', title: 'K', fields: felter })

const slider = { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: 10 }

function vis(
  code: string,
  cfg: typeof config | null = config,
  identitet: { sessionId: string; beskedId: string } = { sessionId: 's1', beskedId: 'm1' },
) {
  // Uden config skal der slet ingen Provider være — det er den faktiske vej
  // for code mode og harness'en, hvor `FladeApiContext` falder til sin default.
  //
  // Præsentationsidentiteten er nu PÅKRÆVET: uden samtale og besked kan to
  // flader med identiske bind-navne ikke skelnes, og de ville dele historik
  // (målt 8/12-2026). En flade uden identitet gemmer derfor intet.
  const indre = (
    <FladeKontrolContext.Provider value>
      <FladePraesentationContext.Provider
        value={{ sessionId: identitet.sessionId, beskedId: identitet.beskedId, instans: '0' }}
      >
        <NativeRichBlock code={code} />
      </FladePraesentationContext.Provider>
    </FladeKontrolContext.Provider>
  )
  return render(
    cfg ? <FladeApiContext.Provider value={cfg}>{indre}</FladeApiContext.Provider> : indre,
  )
}

afterEach(() => {
  apiFetch.mockReset()
  vi.useRealTimers()
})

describe('flade-revisioner i rendereren', () => {
  it('viser tydeligt når revisionshistorikken er utilgængelig', async () => {
    apiFetch.mockRejectedValueOnce({ statusCode: 503 })
    vis(kontrol([slider]))
    expect(await screen.findByText(/Revisionshistorik er midlertidigt utilgængelig/)).toBeInTheDocument()
    expect(screen.getByRole('slider')).toHaveValue('10')
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    await new Promise((resolve) => setTimeout(resolve, 750))
    expect(apiFetch).toHaveBeenCalledTimes(1)
  })
  it('skjuler gammel gemt-status når et nyt gem fejler', async () => {
    apiFetch.mockResolvedValueOnce({ flade_id: 'flade:x', revision: 3, state: { antal: 42 }, created_at: 'synthetic' })
    apiFetch.mockRejectedValueOnce({ statusCode: 503 })
    vis(kontrol([slider]))
    expect(await screen.findByText('Gemt')).toBeInTheDocument()
    expect(screen.queryByText('Gemt som revision 3')).not.toBeInTheDocument()
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    expect(await screen.findByText(/Revisionshistorik er midlertidigt utilgængelig/, {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.queryByText('Gemt')).not.toBeInTheDocument()
  })
  it('marker tidlige ændringer som ikke gemt mens historikken hentes', async () => {
    apiFetch.mockReturnValueOnce(new Promise(() => {}))
    vis(kontrol([slider]))
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    expect(await screen.findByText(/Ændringer gemmes ikke/)).toBeInTheDocument()
    expect(apiFetch).toHaveBeenCalledTimes(1)
  })
  it('henter den gemte revision og bruger dens værdi', async () => {
    apiFetch.mockResolvedValueOnce({
      flade_id: 'flade:x', revision: 3, state: { antal: 42 }, created_at: '2026-12-08T00:00:00Z',
    })
    vis(kontrol([slider]))
    // Den medfødte værdi er 10; den gemte er 42. Uden hentning ville
    // håndtaget stå på 10 og brugeren have mistet sin redigering.
    await waitFor(() => {
      expect(screen.getByRole('slider')).toHaveValue('42')
    })
    expect(screen.getByText('Gemt')).toBeInTheDocument()
    // Identiteten skal med i kaldet — ellers kan serveren ikke afgøre HVILKEN
    // flade der hentes, og to flader med samme struktur ville dele historik.
    const url = String(apiFetch.mock.calls[0]?.[1] ?? '')
    expect(url).toContain('session_id=s1')
    expect(url).toContain('besked_id=m1')
  })

  it('gemmer når håndtaget flyttes', async () => {
    // GET holdes åben med vilje: flytningen sker FØR historikken er hentet,
    // så testen dækker kø-vejen deterministisk i stedet for at race mod
    // hvornår mocken tilfældigvis resolver. Før ventede testen kun på at
    // GET var STARTET; under browserbelastning kunne kø-flush + 600 ms
    // debounce sprænge waitFor's standardvindue på 1000 ms (ustabil 1/3).
    let loesHentning: (v: unknown) => void = () => {}
    apiFetch.mockReturnValueOnce(new Promise((resolve) => { loesHentning = resolve }))
    apiFetch.mockResolvedValueOnce({
      flade_id: 'flade:x', revision: 1, state: { antal: 55 }, created_at: '2026-12-08T00:00:00Z',
    })
    vis(kontrol([slider]))
    await waitFor(() => expect(apiFetch).toHaveBeenCalledTimes(1))

    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    loesHentning(null) // ingen gemt revision endnu

    // Vinduet skal rumme kø-flush + 600 ms debounce med margin.
    await waitFor(() => {
      const gem = apiFetch.mock.calls.find((c) => (c[2] as { method?: string })?.method === 'POST')
      expect(gem).toBeTruthy()
      expect((gem?.[2] as { body: { state: Record<string, unknown> } }).body.state).toEqual({ antal: 55 })
    }, { timeout: 3000 })
    await waitFor(() => expect(screen.getByText('Gemt')).toBeInTheDocument(), { timeout: 3000 })
  })

  it('gemmer ændring foretaget mens historikken hentes', async () => {
    let loesHentning: (v: unknown) => void = () => {}
    apiFetch.mockReturnValueOnce(new Promise((resolve) => { loesHentning = resolve }))
    apiFetch.mockResolvedValueOnce({
      flade_id: 'flade:x', revision: 1, state: { antal: 55 }, created_at: '2026-12-08T00:00:00Z',
    })
    vis(kontrol([slider]))
    fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
    loesHentning(null)
    await waitFor(() => {
      const gem = apiFetch.mock.calls.find((c) => (c[2] as { method?: string })?.method === 'POST')
      expect(gem).toBeTruthy()
      expect((gem?.[2] as { body: { state: Record<string, unknown> } }).body.state).toEqual({ antal: 55 })
    }, { timeout: 3000 })
  })

  it('rører ikke netværket uden config', async () => {
    vis(kontrol([slider]), null)
    fireEvent.change(screen.getByRole('slider'), { target: { value: '33' } })
    // Uden config er fladen stadig interaktiv — den gemmer bare ikke.
    expect(screen.getByRole('slider')).toHaveValue('33')
    expect(apiFetch).not.toHaveBeenCalled()
  })

  it('viser fladen selv om hentningen fejler', async () => {
    apiFetch.mockRejectedValueOnce(new Error('nede'))
    vis(kontrol([slider]))
    // En manglende historik må ikke koste fladen: den viser sin medfødte værdi.
    await waitFor(() => expect(screen.getByRole('slider')).toHaveValue('10'))
  })

  it('ignorerer bind-navne der ikke findes i fladen', async () => {
    apiFetch.mockResolvedValueOnce({
      flade_id: 'flade:x', revision: 2, state: { antal: 7, forsvundet: 99 }, created_at: '2026-12-08T00:00:00Z',
    })
    vis(kontrol([slider]))
    await waitFor(() => expect(screen.getByRole('slider')).toHaveValue('7'))
  })

  it('to flader med identisk struktur i samme samtale henter hver sin historik', async () => {
    // Samme type og samme bind-navn — kun beskeden er forskellig.
    apiFetch.mockResolvedValue({ flade_id: 'flade:x', revision: 1, state: { antal: 1 }, created_at: 'x' })
    vis(kontrol([slider]), config, { sessionId: 's1', beskedId: 'm1' })
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    const foerste = String(apiFetch.mock.calls[0]?.[1] ?? '')

    apiFetch.mockClear()
    vis(kontrol([slider]), config, { sessionId: 's1', beskedId: 'm2' })
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    const anden = String(apiFetch.mock.calls[0]?.[1] ?? '')

    expect(foerste).toContain('besked_id=m1')
    expect(anden).toContain('besked_id=m2')
    expect(foerste).not.toBe(anden)
  })

  it('gemmer intet uden præsentationsidentitet', async () => {
    // Tom besked-id = ingen entydig identitet -> fail-closed, intet kald.
    const indre = (
      <FladeKontrolContext.Provider value>
        <FladePraesentationContext.Provider value={{ sessionId: '', beskedId: '', instans: '' }}>
          <NativeRichBlock code={kontrol([slider])} />
        </FladePraesentationContext.Provider>
      </FladeKontrolContext.Provider>
    )
    render(<FladeApiContext.Provider value={config}>{indre}</FladeApiContext.Provider>)
    fireEvent.change(screen.getByRole('slider'), { target: { value: '77' } })
    expect(screen.getByRole('slider')).toHaveValue('77')
    expect(apiFetch).not.toHaveBeenCalled()
    expect(await screen.findByText(/Ændringer gemmes ikke/)).toBeInTheDocument()
  })
})
