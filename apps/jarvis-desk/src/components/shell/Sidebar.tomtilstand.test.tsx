import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'

// Remote control (5/12-2026): Desk ser alle sessioner, andre klienter kun de
// delte — og standard er slukket. Reglen gaelder CODE-fladen: en ikke-Desk
// klient uden synlige kode-sessioner maa ikke se en tom liste og en «Ny
// samtale»-knap der opretter en session hun ikke kan se. Chat mode rammes
// ikke (Bjørn 5/12-2026), og det holdes fast her i begge retninger.
//
// `vi.hoisted` fordi `vi.mock` løftes op over hele filen: uden den ville
// mock'en referere en variabel der endnu ikke findes.
const { sessionsMock } = vi.hoisted(() => ({
  sessionsMock: { sessions: [] as unknown[], loading: false, loadFejl: '' },
}))

vi.mock('../../hooks/useSessions', () => ({
  useSessions: () => ({
    ...sessionsMock,
    activeId: null,
    select: vi.fn(),
    create: vi.fn(),
    rename: vi.fn(),
    remove: vi.fn(),
    newChat: vi.fn(),
    releaseWorkspace: vi.fn(),
    setWorkspace: vi.fn(),
  }),
}))
vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: null }) }))
vi.mock('../../hooks/useStream', () => ({
  useStream: () => ({ workingSessionId: null }),
  useStreamUdsnit: (vaelg: (v: any) => unknown) => vaelg(({ workingSessionId: null })),
}))
vi.mock('../../lib/api', () => ({
  searchSessions: vi.fn().mockResolvedValue([]),
  getActiveRuns: vi.fn().mockResolvedValue([]),
}))

import { Sidebar } from './Sidebar'

const vis = (surface: 'chat' | 'code' = 'code') =>
  render(<Sidebar surface={surface} onSurface={() => {}} userName="Bjørn" />)

/** Desk = Electron-broen med et værtsnavn; en browser har den ikke. */
const saetDesk = (desk: boolean) => {
  if (desk) {
    ;(window as unknown as { jarvisDesk?: unknown }).jarvisDesk = {
      vaert: { hostname: async () => 'CheifOne' },
    }
  } else {
    delete (window as unknown as { jarvisDesk?: unknown }).jarvisDesk
  }
}

beforeEach(() => {
  sessionsMock.sessions = []
  sessionsMock.loading = false
  sessionsMock.loadFejl = ''
  saetDesk(false)
})
afterEach(() => saetDesk(false))

describe('sidepanelet når ingen session er synlig', () => {
  it('ikke-Desk uden delte sessioner: besked i stedet for liste og «Ny samtale»', () => {
    vis()
    expect(screen.getByText(/Ingen sessioner er delt med denne enhed/i)).toBeInTheDocument()
    // Knappen må ikke stå: den kalder create(), som laver en session der
    // heller ikke er delt — altså en knap der lyver om hvad den gør.
    expect(screen.queryByRole('button', { name: /Ny samtale/i })).toBeNull()
  })

  /** jsdom har ingen `matchMedia`; her ejer vi svaret paa «er skaermen mobil?». */
  const saetMobil = (mobil: boolean) => {
    window.matchMedia = ((query: string) => ({
      matches: mobil,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia
  }
  afterEach(() => {
    delete (window as unknown as { matchMedia?: unknown }).matchMedia
  })

  it('mobil-PWA i tom tilstand: fold-knappen er en pil tilbage til chat mode', () => {
    // Hele venstre panel er den eneste navigation paa mobil. Er det tomt, og
    // mode-vaelgeren vaek, stod man fanget i code mode uden vej tilbage.
    saetMobil(true)
    const skift = vi.fn()
    render(
      <Sidebar surface="code" onSurface={() => {}} onMode={skift} userName="Bjørn" />,
    )
    const pil = screen.getByRole('button', { name: /Tilbage til chat mode/i })
    pil.click()
    expect(skift).toHaveBeenCalledWith('chat')
    // Fold-knappen maa ikke staa samtidig: der er intet at folde.
    expect(screen.queryByRole('button', { name: /Fold sidepanelet/i })).toBeNull()
  })

  it('bred skaerm beholder fold-knappen — pilen hoerer kun til mobil', () => {
    saetMobil(false)
    render(<Sidebar surface="code" onSurface={() => {}} onFold={() => {}} userName="Bjørn" />)
    expect(screen.getByRole('button', { name: /Fold sidepanelet/i })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Tilbage til chat mode/i })).toBeNull()
  })

  it('Desk paa mobil faar ingen pil — den ser alt og er ikke fanget', () => {
    saetDesk(true)
    saetMobil(true)
    render(<Sidebar surface="code" onSurface={() => {}} onFold={() => {}} userName="Bjørn" />)
    expect(screen.queryByRole('button', { name: /Tilbage til chat mode/i })).toBeNull()
  })

  it('navigationen skjules også — Galleri og Rutiner viser session-data', () => {
    // Et panel der stadig kan føre til galleriet eller rutinerne er et læk
    // med en omvej, når klienten ikke må se sessioner.
    vis()
    expect(screen.queryByRole('button', { name: /Rutiner/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /Billeder/i })).toBeNull()
  })

  it('top-baren har også tom tilstand — ikoner og mode-nav væk', () => {
    // Søg, klokke og mode-skift er handlinger i en session-liste der ikke
    // findes. Stod de tilbage, var de ikoner der ikke kunne føre nogen
    // steder hen (Bjørn 5/12-2026).
    vis()
    expect(screen.queryByRole('button', { name: /Søg \(Ctrl\+K\)/i })).toBeNull()
  })

  it('fold-knappen bliver i tom tilstand — den er vejen ud af panelet', () => {
    // Bjørn 5/12-2026: paa mobil er fold-knappen den ENESTE vej ud af
    // sidepanelet. Fjernede man den sammen med de andre ikoner, stod man
    // fast i et tomt panel man ikke kunne lukke.
    render(<Sidebar surface="code" onSurface={() => {}} userName="Bjørn" onFold={() => {}} />)
    expect(screen.getByRole('button', { name: /Fold sidepanelet/i })).toBeInTheDocument()
  })

  it('Desk beholder top-baren — den har noget at vise', () => {
    saetDesk(true)
    vis()
    expect(screen.getByRole('button', { name: /Søg \(Ctrl\+K\)/i })).toBeInTheDocument()
  })

  it('Desk ser «Ny samtale» selv når listen er tom', () => {
    // Desk er kontrolenheden og skal altid kunne oprette en samtale.
    saetDesk(true)
    vis()
    expect(screen.getByRole('button', { name: /Ny samtale/i })).toBeInTheDocument()
    expect(screen.queryByText(/Ingen sessioner er delt med denne enhed/i)).toBeNull()
  })

  it('viser ikke beskeden mens listen stadig hentes', () => {
    // Ellers påstår vi at intet er delt, før vi ved det.
    sessionsMock.loading = true
    vis()
    expect(screen.queryByText(/Ingen sessioner er delt med denne enhed/i)).toBeNull()
  })

  it('viser ikke beskeden efter en fejlet hentning', () => {
    // En fejlet hentning er ikke det samme som «intet er delt».
    sessionsMock.loadFejl = 'Kunne ikke hente samtaler'
    vis()
    expect(screen.queryByText(/Ingen sessioner er delt med denne enhed/i)).toBeNull()
  })

  it('chat mode rammes ikke — den skal virke som den altid har gjort', () => {
    // Remote control hoerer til code-fladen (Bjørn 5/12-2026). I chat mode
    // skal en ikke-Desk klient stadig se «Ny samtale» og ingen besked, ogsaa
    // naar listen er tom.
    vis('chat')
    expect(screen.getByRole('button', { name: /Ny samtale/i })).toBeInTheDocument()
    expect(screen.queryByText(/Ingen sessioner er delt med denne enhed/i)).toBeNull()
  })
})
