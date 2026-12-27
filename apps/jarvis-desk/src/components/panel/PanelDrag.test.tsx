import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { useDockColumn, useDockPanel } from '../../hooks/useDockColumn'
import { BREDDE_NOEGLE } from '../../lib/sidebarBredde'
import { SidebarGreb } from '../shell/SidebarGreb'
import { DeskDock } from './DeskDock'

function pointer(type: string, clientX: number, target: Window | Element = window, pointerId = 1) {
  const event = new MouseEvent('pointer' + type, { clientX, bubbles: true })
  Object.defineProperty(event, 'pointerId', { value: pointerId })
  fireEvent(target, event)
}

function Editor() {
  const tools = useDockColumn('tools')
  const env = useDockColumn('env')
  const [open, toggle, mounted] = useDockPanel('files', tools)
  return <>
    <button aria-pressed={open} onClick={() => toggle(o => !o)}>Filer</button>
    <button onClick={env.show}>Vis miljø</button>
    <DeskDock envColumn={env} toolsColumn={tools} fuldRude=""
      envPanel={<input aria-label="miljø" />}
      toolPanels={mounted ? [{ id: 'files', node: <textarea aria-label="kladde" /> }] : []} />
  </>
}

beforeEach(() => {
  localStorage.clear()
  document.documentElement.style.removeProperty('--sidebar-bredde')
})

describe('Panelgreb', () => {
  it('lukker først ved slip og husker sidste almindelige bredde', () => {
    localStorage.setItem(BREDDE_NOEGLE, '345')
    const close = vi.fn()
    render(<SidebarGreb onClose={close} />)
    const handle = screen.getByRole('separator')
    pointer('down', 345, handle)
    pointer('move', 30)
    expect(screen.getByText('Slip for at lukke')).toBeInTheDocument()
    expect(close).not.toHaveBeenCalled()
    pointer('up', 30, window, 2)
    expect(close).not.toHaveBeenCalled()
    pointer('up', 30)
    expect(close).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(BREDDE_NOEGLE)).toBe('345')
    expect(document.documentElement.style.getPropertyValue('--sidebar-bredde')).toBe('345px')
  })

  it('kan trækkes tilbage og gemme ny bredde', () => {
    const close = vi.fn()
    render(<SidebarGreb onClose={close} />)
    pointer('down', 290, screen.getByRole('separator'))
    pointer('move', 12)
    pointer('move', 333)
    expect(screen.queryByText('Slip for at lukke')).toBeNull()
    pointer('up', 333)
    expect(close).not.toHaveBeenCalled()
    expect(localStorage.getItem(BREDDE_NOEGLE)).toBe('333')
  })

  it.each(['Escape', 'cancel', 'blur'])('afbryder miljøtræk ved %s', reason => {
    render(<Editor />)
    pointer('down', 600, screen.getByRole('separator'))
    pointer('move', 992)
    expect(screen.getByText('Slip for at lukke')).toBeInTheDocument()
    if (reason === 'Escape') fireEvent.keyDown(window, { key: 'Escape' })
    else if (reason === 'cancel') pointer('cancel', 992)
    else fireEvent.blur(window)
    pointer('up', 992)
    expect(screen.getByTestId('desk-env-col')).toHaveStyle({ width: '412px' })
    expect(document.body).not.toHaveClass('desk-resizing-col')
    expect(localStorage.getItem('jarvis-desk:env-bredde')).toBeNull()
  })

  it('starter først et tidligere foldet værktøj når kolonnen åbnes', () => {
    localStorage.setItem('jarvis-desk:folded:tools', 'true')
    localStorage.setItem('jarvis-desk:panel:files', 'true')
    render(<Editor />)
    expect(screen.queryByLabelText('kladde')).toBeNull()
    fireEvent.click(screen.getByText('Filer'))
    expect(screen.getByLabelText('kladde')).toBeInTheDocument()
  })

  it('skjuler kolonner uafhængigt uden at genstarte editoren', () => {
    render(<Editor />)
    const files = screen.getByText('Filer')
    fireEvent.click(files)
    const editor = screen.getByLabelText('kladde')
    fireEvent.change(editor, { target: { value: 'stadig i gang' } })
    editor.scrollTop = 42
    pointer('down', 280, screen.getByRole('separator', { name: /miljøpanelets/ }))
    pointer('move', 585)
    pointer('up', 585)
    expect(screen.getByTestId('desk-env-col')).toHaveClass('desk-slot-hidden')
    expect(files).toHaveAttribute('aria-pressed', 'true')
    pointer('down', 440, screen.getByRole('separator', { name: /panelbredden/ }))
    pointer('move', 1002)
    pointer('up', 1002)
    expect(screen.getByTestId('desk-dock')).toHaveClass('desk-slot-hidden')
    expect(files).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(files)
    expect(screen.getByTestId('desk-tools-col')).toHaveStyle({ width: '575px' })
    expect(screen.getByLabelText('kladde')).toBe(editor)
    expect(editor).toHaveValue('stadig i gang')
    expect(editor.scrollTop).toBe(42)
    fireEvent.click(screen.getByText('Vis miljø'))
    expect(screen.getByTestId('desk-env-col')).not.toHaveClass('desk-slot-hidden')
  })
})
