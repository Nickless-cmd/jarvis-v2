import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { JarvisBrowserPanel } from './JarvisBrowserPanel'

/**
 * Panelet tegner IKKE siden — den er en WebContentsView som Electron lægger
 * oven på vinduet. Det panelet skal kunne, er at MELDE hvor hullet er, og at
 * vise fanerne. Derfor måles netop de to ting her.
 */
// ResizeObserver-stubben bor i src/test/setup.ts — se hvorfor der.

const saetRect = vi.fn(async () => true)
const saetSynlig = vi.fn(async () => true)
const naviger = vi.fn(async () => true)
const tilbage = vi.fn(async () => true)
const frem = vi.fn(async () => true)
const genindlaes = vi.fn(async () => true)
const aabn = vi.fn(async () => ({ id: 3, url: '', titel: '', aktiv: true, kanTilbage: false, kanFrem: false, henter: true }))
const faner = vi.fn(async () => [
  { id: 1, url: 'https://eksempel.dk/a', titel: 'Side A', aktiv: true, kanTilbage: true, kanFrem: false, henter: false },
  { id: 2, url: 'https://eksempel.dk/b', titel: '', aktiv: false, kanTilbage: false, kanFrem: false, henter: false },
])

const launchLaes = vi.fn(async () => [
  { navn: 'ui', kommando: 'npm run dev', port: 5173, cwd: 'apps/jarvis-desk' },
  { navn: 'desk', kommando: 'npm run dev:desk', port: 5174, cwd: 'apps/jarvis-desk' },
])

function broPaa(medLaunch = true) {
  ;(window as unknown as { jarvisDesk?: unknown }).jarvisDesk = {
    browser: {
      saetRect, saetSynlig, faner, vaelg: vi.fn(), luk: vi.fn(),
      aabn, naviger, tilbage, frem, genindlaes,
    },
    ...(medLaunch ? { launch: { laes: launchLaes } } : {}),
  }
}

describe('JarvisBrowserPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    delete (window as unknown as { jarvisDesk?: unknown }).jarvisDesk
  })

  it('er helt væk når panelet er lukket', () => {
    broPaa()
    const { container } = render(<JarvisBrowserPanel aaben={false} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('siger fra uden desk-broen i stedet for at tegne et tomt hul', () => {
    render(<JarvisBrowserPanel aaben />)
    expect(screen.getByText(/kræver desk-appen/i)).toBeTruthy()
  })

  it('melder hullets rektangel til main — ellers ved visningen ikke hvor den skal ligge', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(saetRect).toHaveBeenCalled())
    const arg = saetRect.mock.calls.at(0)?.at(0) as unknown as Record<string, number>
    expect(arg).toBeTruthy()
    for (const n of ['x', 'y', 'width', 'height']) {
      expect(typeof arg[n]).toBe('number')
    }
  })

  it('taender visningen når panelet åbnes', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(saetSynlig).toHaveBeenCalledWith(true))
  })

  // Hed før «falder tilbage på sin url» og målte netop dét. Den regel er
  // ÆNDRET med vilje 21/9-2026: en hel url fylder hele fanen og siger mindre
  // end værtsnavnet — «eksempel.dk» frem for «https://eksempel.dk/b?x=1#y».
  it('viser fanerne, og en fane uden titel falder tilbage på sit værtsnavn', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    expect(await screen.findByText('Side A')).toBeTruthy()
    expect(await screen.findByText('eksempel.dk')).toBeTruthy()
    expect(screen.queryByText('https://eksempel.dk/b')).toBeNull()
  })

  /**
   * Adresselinjen.
   *
   * Broen KUNNE navigere hele tiden — `naviger()` lå der ubrugt — men der var
   * ingen vej til den fra fladen. Ruden kunne åbne about:blank og derefter
   * ingenting. Det er ikke en manglende funktion, det er en ukoblet funktion,
   * og det er den slags der ser færdig ud i koden (21/9-2026).
   */
  it('sender adressen videre når man trykker retur', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    const felt = await screen.findByLabelText('Adresse') as HTMLInputElement
    // Vent paa at fanen er laest. Foer `aktiv` findes, gaar Enter til `aabn`
    // — ikke `naviger` — saa testen maalte en anden vej end den den hedder.
    // Samme race som knapperne: elementet findes foer tilstanden goer.
    await waitFor(() => expect(felt.value).toBe('https://eksempel.dk/a'))
    // Fokus foerst — det er dét der holder pollet fra at aede tastningen, og
    // det er ogsaa det en bruger goer. Uden fokus er vaernet ikke i kraft.
    felt.focus()
    fireEvent.change(felt, { target: { value: 'github.com' } })
    fireEvent.keyDown(felt, { key: 'Enter' })
    await waitFor(() => expect(naviger).toHaveBeenCalledWith('github.com'))
  })

  it('følger den aktive fanes adresse — men overskriver ikke det man selv skriver', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    const felt = await screen.findByLabelText('Adresse') as HTMLInputElement
    await waitFor(() => expect(felt.value).toBe('https://eksempel.dk/a'))
    felt.focus()
    fireEvent.change(felt, { target: { value: 'halvt skre' } })
    // Pollet kører hvert 2. sekund; uden værnet ville det æde tastningen.
    await new Promise((r) => setTimeout(r, 60))
    expect(felt.value).toBe('halvt skre')
  })

  it('gør pilen grå når historikken ikke fører nogen steder', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(screen.getByLabelText('Tilbage')).toBeEnabled())
    expect(screen.getByLabelText('Frem')).toBeDisabled()
  })

  it('kalder tilbage og genindlæs på den aktive fane', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    // Vent paa at fanen har meldt sin historik. Begge knapper er DISABLED
    // indtil da (`disabled={!aktiv?.kanTilbage}` / `!aktiv`), og et klik paa
    // en disabled knap kalder ingen handler. `findByLabelText` giver elementet
    // med det samme — ogsaa mens det er doedt — saa klikket kunne ramme forbi.
    // Maalt 5/10-2026: fejlede paa CI's langsommere runner, groen lokalt.
    await waitFor(() => expect(screen.getByLabelText('Tilbage')).toBeEnabled())
    fireEvent.click(screen.getByLabelText('Tilbage'))
    fireEvent.click(screen.getByLabelText('Genindlæs'))
    await waitFor(() => expect(tilbage).toHaveBeenCalled())
    expect(genindlaes).toHaveBeenCalledWith({ id: 1, url: 'https://eksempel.dk/a', henter: false })
  })

  it('sender Stop for præcis den fane og adresse, der var vist ved klik', async () => {
    broPaa()
    const active = (await faner())[0]!
    faner.mockResolvedValueOnce([{ ...active, henter: true }])
    render(<JarvisBrowserPanel aaben />)
    fireEvent.click(await screen.findByLabelText('Stop'))
    expect(genindlaes).toHaveBeenCalledWith({ id: 1, url: active.url, henter: true })
    await screen.findByLabelText('Genindlæs')
  })

  /**
   * Lukningen.
   *
   * Webvisningen er et SOESKENDE-lag i vinduet, ikke en del af React-traeet.
   * Den forsvinder ikke af at React holder op med at tegne panelet — nogen
   * skal sige det til main. Fladerne tegner ruden som `{browserOpen && …}`,
   * saa komponenten afmonteres ved lukning og effekten faar aldrig et
   * `aaben === false` at reagere paa. Resultatet: panelet var vaek, og siden
   * blev staaende oven paa vinduet (Bjørn 21/9-2026: «jeg kan ikk lukke
   * browseren … så bliver den stående»).
   */
  it('skjuler visningen naar ruden AFMONTERES — ikke kun naar aaben bliver falsk', async () => {
    broPaa()
    const { unmount } = render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(saetSynlig).toHaveBeenCalledWith(true))
    saetSynlig.mockClear()
    unmount()
    expect(saetSynlig).toHaveBeenCalledWith(false)
  })

  it('har samme ⤢ og × som de to andre ruder i skinnen', async () => {
    broPaa()
    const onFuld = vi.fn()
    const onClose = vi.fn()
    render(<JarvisBrowserPanel aaben onFuld={onFuld} onClose={onClose} />)
    fireEvent.click(await screen.findByLabelText('Fuld visning'))
    fireEvent.click(screen.getByLabelText('Luk'))
    expect(onFuld).toHaveBeenCalledWith(true)
    expect(onClose).toHaveBeenCalled()
  })

  it('viser hovedet ogsaa uden broen — ellers kunne man ikke lukke den igen', () => {
    const onClose = vi.fn()
    render(<JarvisBrowserPanel aaben onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Luk'))
    expect(onClose).toHaveBeenCalled()
  })

  it('viser dev-server-liste fra launch-broen i tom-tilstand og åbner via play-knap', async () => {
    faner.mockResolvedValueOnce([])
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    expect(await screen.findByText('ui')).toBeTruthy()
    expect(screen.getByText(':5173')).toBeTruthy()
    expect(screen.getByText('desk')).toBeTruthy()
    expect(screen.getByText(':5174')).toBeTruthy()
    expect(screen.getByText(/Kør en server for at forhåndsvise din app/i)).toBeTruthy()
    expect(screen.getByText(/Rediger listen i \.claude\/launch\.json\./i)).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Åbn desk på port 5174'))
    await waitFor(() => expect(aabn).toHaveBeenCalledWith('http://localhost:5174'))
  })

  it('falder tilbage til «Ingen faner endnu» når launch-broen giver tom liste', async () => {
    faner.mockResolvedValueOnce([])
    launchLaes.mockResolvedValueOnce([])
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    expect(await screen.findByText('Ingen faner endnu. Skriv en adresse ovenfor.')).toBeTruthy()
  })

  it('har placeholder «Skriv en URL» i adressefeltet', async () => {
    broPaa()
    render(<JarvisBrowserPanel aaben />)
    const felt = await screen.findByLabelText('Adresse')
    expect(felt.getAttribute('placeholder')).toBe('Skriv en URL')
  })

  it('kopierer aktiv URL via inline-knappen i adresselinjen og deaktiverer uden aktiv fane', async () => {
    const writeText = vi.fn(async () => undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })

    faner.mockResolvedValueOnce([])
    broPaa()
    const { unmount } = render(<JarvisBrowserPanel aaben />)
    const kopierTom = await screen.findByLabelText('Kopiér URL')
    expect(kopierTom).toBeDisabled()
    unmount()

    broPaa()
    render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(screen.getByLabelText('Kopiér URL')).toBeEnabled())
    fireEvent.click(screen.getByLabelText('Kopiér URL'))
    expect(writeText).toHaveBeenCalledWith('https://eksempel.dk/a')
  })

  it('viser «⋯»-menu med «Åbn i ekstern browser» og «Kopiér URL», deaktiveret uden aktiv fane', async () => {
    const writeText = vi.fn(async () => undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null)

    faner.mockResolvedValueOnce([])
    broPaa()
    const { unmount } = render(<JarvisBrowserPanel aaben />)
    fireEvent.click(await screen.findByLabelText('Flere handlinger'))
    expect(screen.getByRole('menuitem', { name: 'Åbn i ekstern browser' })).toBeDisabled()
    expect(screen.getByRole('menuitem', { name: 'Kopiér URL' })).toBeDisabled()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
    unmount()

    broPaa()
    render(<JarvisBrowserPanel aaben />)
    await waitFor(() => expect(screen.getByLabelText('Kopiér URL')).toBeEnabled())
    fireEvent.click(screen.getByLabelText('Flere handlinger'))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Åbn i ekstern browser' }))
    expect(openSpy).toHaveBeenCalledWith('https://eksempel.dk/a', '_blank')
    expect(screen.queryByRole('menu')).toBeNull()

    fireEvent.click(screen.getByLabelText('Flere handlinger'))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Kopiér URL' }))
    expect(writeText).toHaveBeenCalledWith('https://eksempel.dk/a')
    openSpy.mockRestore()
  })
})
