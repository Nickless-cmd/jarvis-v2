import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MessageReaction } from './MessageReaction'

describe('MessageReaction', () => {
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
