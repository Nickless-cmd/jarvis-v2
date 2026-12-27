import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MessageReaction } from './MessageReaction'

describe('MessageReaction', () => {
  it('keeps touch search usable when the keyboard covers the trigger', async () => {
    const viewport = Object.assign(new EventTarget(), { width: 320, height: 740, offsetTop: 0, offsetLeft: 0 })
    vi.stubGlobal('visualViewport', viewport)
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    const change = vi.fn(async () => true)
    const view = render(<MessageReaction placement="action" onChange={change} />)
    try {
      const trigger = screen.getByRole('button', { name: 'Tilføj reaktion' })
      trigger.getBoundingClientRect = () => new DOMRect(45, 600, 22, 22)
      fireEvent.click(trigger)
      const search = screen.getByRole('searchbox')
      expect(search).not.toHaveFocus()
      search.focus()
      viewport.height = 300
      viewport.offsetTop = 42
      act(() => { viewport.dispatchEvent(new Event('resize')) })
      expect(screen.getByRole('dialog')).toHaveStyle({ top: '50px', left: '8px', height: '284px' })
      fireEvent.change(search, { target: { value: 'computer' } })
      fireEvent.click(screen.getByRole('button', { name: 'Reager med computer 💻' }))
      await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
      expect(change).toHaveBeenCalledTimes(1)
      expect(change).toHaveBeenCalledWith('💻')
    } finally {
      view.unmount()
      vi.unstubAllGlobals()
    }
  })

  it('searches categories, sets a reaction and lets the user retract it', async () => {
    const change = vi.fn(async () => true)
    const { rerender } = render(<MessageReaction onChange={change} />)
    fireEvent.click(screen.getByRole('button', { name: 'Tilføj reaktion' }))
    fireEvent.change(screen.getByRole('searchbox', { name: 'Søg emoji' }), { target: { value: 'computer' } })
    fireEvent.click(screen.getByRole('button', { name: 'Reager med computer 💻' }))
    await waitFor(() => expect(change).toHaveBeenCalledWith('💻'))
    rerender(<MessageReaction reaction="💻" onChange={change} />)
    fireEvent.click(screen.getByRole('button', { name: 'Skift reaktion' }))
    fireEvent.click(screen.getByRole('button', { name: 'Fjern reaktion' }))
    await waitFor(() => expect(change).toHaveBeenLastCalledWith(''))
  })

  it('shows only one emoji when the badge is editable', () => {
    render(<MessageReaction reaction="💻" onChange={() => true} />)
    expect(screen.getAllByText('💻')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Skift reaktion' }).textContent).toBe('💻')
  })

  it('renders the same read-only badge contract without a picker', () => {
    render(<MessageReaction reaction="👨‍💻" />)
    expect(screen.getByLabelText('Reaktion 👨‍💻')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Tilføj reaktion' })).toBeNull()
  })
  it.each(['refused', 'thrown'])('keeps the picker and focus recovery after a %s save', async (failure) => {
    const change = vi.fn(async () => { if (failure === 'thrown') throw new Error('fixture'); return false })
    render(<MessageReaction placement="action" onChange={change} />)
    const trigger = screen.getByRole('button', { name: 'Tilføj reaktion' })
    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('button', { name: 'Reager med computer 💻' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Kunne ikke gemme reaktionen')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })

  it('dismisses outside and through the explicit close control', () => {
    render(<MessageReaction placement="action" onChange={() => true}/>)
    const trigger=screen.getByRole('button',{name:'Tilføj reaktion'})
    fireEvent.click(trigger)
    fireEvent.pointerDown(document.body)
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('button',{name:'Luk reaktionsvælger'}))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(trigger).toHaveFocus()
  })

})
