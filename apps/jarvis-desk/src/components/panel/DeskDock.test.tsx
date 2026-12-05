import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { useState } from 'react'
import { DeskDock } from './DeskDock'

describe('DeskDock — uafhængige paneler, stabling og maksimering uden afmontering', () => {
  beforeEach(() => {
    localStorage.removeItem('jarvis-desk:env-bredde')
    localStorage.removeItem('jarvis-desk:skinne-bredde')
  })

  it('matcher referencebredderne for Miljø og et selvstændigt ændringspanel', () => {
    const { rerender } = render(
      <DeskDock
        envPanel={<div>Miljø</div>}
        toolPanels={[]}
        fuldRude=""
      />,
    )

    expect(screen.getByTestId('desk-env-col')).toHaveStyle({ width: '412px' })

    rerender(
      <DeskDock
        toolPanels={[{ id: 'changes', node: <div>Ændringer</div> }]}
        fuldRude=""
      />,
    )

    expect(screen.getByTestId('desk-tools-col')).toHaveStyle({ width: '575px' })
  })

  it('migrerer de gamle standardbredder uden at nulstille brugerens resize', () => {
    localStorage.setItem('jarvis-desk:env-bredde', '320')
    localStorage.setItem('jarvis-desk:skinne-bredde', '480')

    const { rerender } = render(
      <DeskDock
        envPanel={<div>Miljø</div>}
        toolPanels={[]}
        fuldRude=""
      />,
    )

    expect(screen.getByTestId('desk-env-col')).toHaveStyle({ width: '412px' })
    rerender(<div />)
    rerender(
      <DeskDock
        toolPanels={[{ id: 'changes', node: <div>Ændringer</div> }]}
        fuldRude=""
      />,
    )
    expect(screen.getByTestId('desk-tools-col')).toHaveStyle({ width: '575px' })

    localStorage.setItem('jarvis-desk:env-bredde', '390')
    localStorage.setItem('jarvis-desk:skinne-bredde', '640')
    rerender(<div />)
    rerender(
      <DeskDock
        envPanel={<div>Miljø</div>}
        toolPanels={[]}
        fuldRude=""
      />,
    )

    expect(screen.getByTestId('desk-env-col')).toHaveStyle({ width: '390px' })
    rerender(<div />)
    rerender(
      <DeskDock
        toolPanels={[{ id: 'changes', node: <div>Ændringer</div> }]}
        fuldRude=""
      />,
    )
    expect(screen.getByTestId('desk-tools-col')).toHaveStyle({ width: '640px' })
  })

  it('viser Miljø i egen kolonne side om side med vertikalt stablede arbejdspaneler', () => {
    render(
      <DeskDock
        envPanel={<div data-testid="env">Miljø</div>}
        toolPanels={[
          { id: 'terminal', node: <div data-testid="term">Terminal</div> },
          { id: 'changes', node: <div data-testid="chg">Ændringer</div> },
        ]}
        fuldRude=""
      />,
    )
    expect(screen.getByTestId('desk-env-col')).toBeInTheDocument()
    expect(screen.getByTestId('desk-tools-col')).toBeInTheDocument()
    expect(screen.getByTestId('env')).toBeVisible()
    expect(screen.getByTestId('term')).toBeVisible()
    expect(screen.getByTestId('chg')).toBeVisible()
    // Horisontal splitter mellem Terminal og Ændringer
    expect(screen.getByRole('separator', { name: /højdefordeling mellem terminal og changes/i })).toBeInTheDocument()
  })

  it('bevarer søskendepaneler monteret i DOM ved maksimering og gendannelse (ingen terminal-reset)', () => {
    const unmountSpy = vi.fn()
    function StatefulTerminal() {
      const [val, setVal] = useState('bevaret-session')
      return (
        <div>
          <input aria-label="term-input" value={val} onChange={(e) => setVal(e.target.value)} />
          <button type="button" onClick={unmountSpy}>noop</button>
        </div>
      )
    }
    const { rerender } = render(
      <DeskDock
        envPanel={<div data-testid="env">Miljø</div>}
        toolPanels={[
          { id: 'terminal', node: <StatefulTerminal /> },
          { id: 'changes', node: <div data-testid="chg">Ændringer</div> },
        ]}
        fuldRude=""
      />,
    )
    const input = screen.getByLabelText('term-input') as HTMLInputElement
    fireEvent.change(input, { target: { value: 'ny-kommando' } })
    expect(input.value).toBe('ny-kommando')

    // Maksimér Ændringer → Terminal skjules med CSS men AFMONTERES IKKE.
    rerender(
      <DeskDock
        envPanel={<div data-testid="env">Miljø</div>}
        toolPanels={[
          { id: 'terminal', node: <StatefulTerminal /> },
          { id: 'changes', node: <div data-testid="chg">Ændringer</div> },
        ]}
        fuldRude="changes"
      />,
    )
    expect(document.querySelector('.desk-dock.er-fuld')).toBeInTheDocument()
    expect(screen.getByLabelText('term-input')).toBeInTheDocument()

    // Gendan → Terminal har stadig sin nøjagtige tilstand.
    rerender(
      <DeskDock
        envPanel={<div data-testid="env">Miljø</div>}
        toolPanels={[
          { id: 'terminal', node: <StatefulTerminal /> },
          { id: 'changes', node: <div data-testid="chg">Ændringer</div> },
        ]}
        fuldRude=""
      />,
    )
    expect((screen.getByLabelText('term-input') as HTMLInputElement).value).toBe('ny-kommando')
  })

  it('understøtter tastatur-resizing af kolonnebredde og vertikal splitter', () => {
    render(
      <DeskDock
        envPanel={<div>Miljø</div>}
        toolPanels={[
          { id: 'files', node: <div>Filer</div> },
          { id: 'jobs', node: <div>Baggrund</div> },
        ]}
        fuldRude=""
      />,
    )
    const envHandle = screen.getByRole('separator', { name: /miljøpanelets bredde/i })
    const before = Number(envHandle.getAttribute('aria-valuenow'))
    fireEvent.keyDown(envHandle, { key: 'ArrowLeft' })
    const after = Number(envHandle.getAttribute('aria-valuenow'))
    expect(after).toBeGreaterThan(before)

    const vsplit = screen.getByRole('separator', { name: /højdefordeling mellem files og jobs/i })
    fireEvent.keyDown(vsplit, { key: 'ArrowDown' })
    const filesSlot = document.querySelector('[data-dock-slot="files"]')?.parentElement as HTMLElement
    expect(Number(filesSlot.style.flexGrow)).toBeGreaterThan(1)
  })

  it('bevarer igangværende streaming og samtale-DOM-identitet når paneler åbnes, lukkes og maksimeres', () => {
    function StreamingConversation({ chunks }: { chunks: string[] }) {
      return (
        <div className="desk-conversation-col" data-testid="streaming-conv">
          <div className="transcript" data-testid="streaming-transcript">
            {chunks.join('')}
          </div>
        </div>
      )
    }

    function Harness({ openPanels, fuldRude, chunks }: { openPanels: string[]; fuldRude: string; chunks: string[] }) {
      return (
        <div className="desk-workspace-body">
          <div className={`desk-conversation-col${fuldRude ? ' er-skjult-for-fuld' : ''}`} data-testid="conv-shell">
            <StreamingConversation chunks={chunks} />
          </div>
          <DeskDock
            envPanel={openPanels.includes('env') ? <div>Miljø</div> : null}
            toolPanels={openPanels.filter((p) => p !== 'env').map((id) => ({ id, node: <div>{id}</div> }))}
            fuldRude={fuldRude}
          />
        </div>
      )
    }

    const { rerender } = render(<Harness openPanels={[]} fuldRude="" chunks={['Del 1 ']} />)
    const convNode = screen.getByTestId('streaming-conv')
    const transcriptNode = screen.getByTestId('streaming-transcript')

    // Åbn Miljø + Ændringer midt under streaming
    rerender(<Harness openPanels={['env', 'changes']} fuldRude="" chunks={['Del 1 ', 'Del 2 ']} />)
    expect(screen.getByTestId('streaming-conv')).toBe(convNode)
    expect(screen.getByTestId('streaming-transcript')).toBe(transcriptNode)
    expect(transcriptNode).toHaveTextContent('Del 1 Del 2')

    // Maksimér Ændringer og modtag endnu et stream-chunk
    rerender(<Harness openPanels={['env', 'changes']} fuldRude="changes" chunks={['Del 1 ', 'Del 2 ', 'Del 3']} />)
    expect(screen.getByTestId('streaming-conv')).toBe(convNode)
    expect(transcriptNode).toHaveTextContent('Del 1 Del 2 Del 3')

    // Gendan og luk alle paneler
    rerender(<Harness openPanels={[]} fuldRude="" chunks={['Del 1 ', 'Del 2 ', 'Del 3']} />)
    expect(screen.getByTestId('streaming-conv')).toBe(convNode)
    expect(screen.getByTestId('streaming-transcript')).toBe(transcriptNode)
    expect(transcriptNode).toHaveTextContent('Del 1 Del 2 Del 3')
  })
describe('DeskDock — mobil-PWA lægger panelet over samtalen (Bjoern 5/12-2026)', () => {
  const bredde = (w: number) => {
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: w })
  }
  const somDesk = (paa: boolean) => {
    const w = window as unknown as { jarvisDesk?: { vaert?: { hostname?: () => Promise<string> } } }
    if (paa) w.jarvisDesk = { vaert: { hostname: () => Promise.resolve('CheifOne') } }
    else delete w.jarvisDesk
  }

  beforeEach(() => {
    localStorage.removeItem('jarvis-desk:env-bredde')
    localStorage.removeItem('jarvis-desk:skinne-bredde')
    somDesk(false)
    bredde(390)
  })

  const vis = () =>
    render(
      <DeskDock
        envPanel={<div>Miljø</div>}
        toolPanels={[{ id: 'changes', node: <div>Ændringer</div> }]}
        fuldRude=""
      />,
    )

  it('giver panelet fuld bredde paa en telefon i PWA', () => {
    vis()
    const dock = screen.getByTestId('desk-dock')
    expect(dock).toHaveClass('er-mobil')
    // Bredden maa IKKE laases til 412/575 px — det var netop det der klippede
    // indholdet til «Denn…» og «Ch… 11t» paa telefonen.
    expect(screen.getByTestId('desk-env-col').style.width).toBe('')
    expect(screen.getByTestId('desk-tools-col').style.width).toBe('')
    // Traek-haandtagene findes ikke paa touch.
    expect(document.querySelectorAll('.desk-col-handle').length).toBe(0)
  })

  it('lader Desk beholde sidekolonnen, ogsaa paa en smal skaerm', () => {
    somDesk(true)
    bredde(390)
    vis()
    expect(screen.getByTestId('desk-dock')).not.toHaveClass('er-mobil')
    // Desk beholder sidekolonnen OG sine traek-haandtag, ogsaa naar skaermen er
    // smal — den klemte bredde er den eksisterende adfaerd, ikke mobil-formen.
    expect(document.querySelectorAll('.desk-col-handle').length).toBe(2)
  })

  it('lader bred web beholde sidekolonnen', () => {
    bredde(1440)
    vis()
    expect(screen.getByTestId('desk-dock')).not.toHaveClass('er-mobil')
    expect(screen.getByTestId('desk-tools-col')).toHaveStyle({ width: '575px' })
  })
})
})
