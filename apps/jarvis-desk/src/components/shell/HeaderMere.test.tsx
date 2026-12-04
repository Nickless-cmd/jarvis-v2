import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { HeaderMere } from './HeaderMere'

const valg = () => [
  { id: 'figur', navn: 'Jarvis-figuren på skrivebordet', ikon: null, aktiv: true, onClick: vi.fn() },
  { id: 'filer', navn: 'Filer', ikon: null, aktiv: false, onClick: vi.fn() },
  { id: 'stemme', navn: 'Samtale med Jarvis (stemme)', ikon: null, onClick: vi.fn() },
]

describe('HeaderMere — flere-menuen (19/9-2026)', () => {
  it('lukket: kun én knap med lodrette prikker', () => {
    render(<HeaderMere valg={valg()} />)
    expect(screen.getByRole('button', { name: 'Flere valg' })).toBeInTheDocument()
    expect(screen.queryByRole('menu')).toBeNull()
  })

  it('åben: kontakter med flueben, handlinger uden — og INGEN Visning', () => {
    // 4/12-2026 (Bjørn): Visning flyttet ud af menuen til arbejdsfladen.
    render(<HeaderMere valg={valg()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Flere valg' }))
    expect(screen.queryByRole('menuitemradio')).toBeNull()
    expect(screen.queryByText('Visning')).toBeNull()
    expect(screen.getByRole('menuitemcheckbox', { name: /Jarvis-figuren/ })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('menuitemcheckbox', { name: /Filer/ })).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByRole('menuitem', { name: /Samtale med Jarvis/ })).toBeInTheDocument()
  })

  it('et valg udføres og lukker menuen; Escape lukker også', () => {
    const v = valg()
    render(<HeaderMere valg={v} />)
    fireEvent.click(screen.getByRole('button', { name: 'Flere valg' }))
    fireEvent.click(screen.getByRole('menuitemcheckbox', { name: /Filer/ }))
    expect(v[1]!.onClick).toHaveBeenCalled()
    expect(screen.queryByRole('menu')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Flere valg' }))
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
  })

  it('chat-fladen skjuler Side-opgaver — code beholder dem', () => {
    // Bjørn 17/10-2026: «i 3 priks menu'en skal visning fjernes og side-opgaver
    // menu. men kun for chat mode ikk for code mode».
    const medSideopgaver = [
      ...valg(),
      { id: 'sideopgaver', navn: 'Side-opgaver', ikon: null, aktiv: false, onClick: vi.fn() },
    ]

    render(<HeaderMere flade="chat" valg={medSideopgaver} />)
    fireEvent.click(screen.getByRole('button', { name: 'Flere valg' }))
    expect(screen.queryByRole('menuitemradio')).toBeNull()
    expect(screen.queryByText('Visning')).toBeNull()
    expect(screen.queryByRole('menuitemcheckbox', { name: /Side-opgaver/ })).toBeNull()
    // De øvrige valg står uændret.
    expect(screen.getByRole('menuitemcheckbox', { name: /Filer/ })).toBeInTheDocument()
  })

  it('code-fladen beholder Side-opgaver', () => {
    const medSideopgaver = [
      ...valg(),
      { id: 'sideopgaver', navn: 'Side-opgaver', ikon: null, aktiv: false, onClick: vi.fn() },
    ]
    render(<HeaderMere flade="code" valg={medSideopgaver} />)
    fireEvent.click(screen.getByRole('button', { name: 'Flere valg' }))
    expect(screen.queryByRole('menuitemradio')).toBeNull()
    expect(screen.getByRole('menuitemcheckbox', { name: /Side-opgaver/ })).toBeInTheDocument()
  })
})
