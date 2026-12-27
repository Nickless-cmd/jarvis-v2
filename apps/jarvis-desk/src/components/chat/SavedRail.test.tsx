import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { SavedRail } from './SavedRail'

const anchors = Array.from({ length: 30 }, (_, n) => ({
  id: String(n), label: 'Kapitel ' + n, svar: 'Uddrag ' + n,
  slags: n === 19 ? 'fastgjort' as const : 'kapitel' as const, fejl: n === 17,
}))
afterEach(() => vi.useRealTimers())

it('opens and closes after the intended hover delays without scrolling the transcript', () => {
  vi.useFakeTimers()
  const jump = vi.fn()
  const { container } = render(<SavedRail anchors={anchors} active="29" jump={jump} togglePin={vi.fn()} />)
  const rail = screen.getByRole('navigation')
  expect(container.querySelectorAll('i')).toHaveLength(5)
  expect(container.querySelector('i:last-child')).toHaveClass('here')
  fireEvent.mouseEnter(rail)
  act(() => vi.advanceTimersByTime(219))
  expect(screen.queryByText('Kapitel 19')).toBeNull()
  act(() => vi.advanceTimersByTime(1))
  expect(screen.getByText('Uddrag 19')).toBeInTheDocument()
  expect(screen.getByText('Turen endte i en fejl')).toBeInTheDocument()
  fireEvent.mouseLeave(rail)
  act(() => vi.advanceTimersByTime(239))
  expect(screen.getByText('Kapitel 19')).toBeInTheDocument()
  act(() => vi.advanceTimersByTime(1))
  expect(screen.queryByText('Kapitel 19')).toBeNull()
  expect(jump).not.toHaveBeenCalled()
})

it('holds open, filters, toggles the exact pin and jumps to an earlier chapter', () => {
  const jump = vi.fn(), pin = vi.fn()
  render(<SavedRail anchors={anchors} active="0" jump={jump} togglePin={pin} />)
  const button = screen.getByRole('button', { name: 'Find i samtalen' })
  fireEvent.click(button)
  fireEvent.mouseLeave(screen.getByRole('navigation'))
  fireEvent.click(screen.getByText('Fastgjorte 1'))
  expect(screen.queryByText('Kapitel 1')).toBeNull()
  fireEvent.click(screen.getByLabelText('Frigør Kapitel 19'))
  expect(pin).toHaveBeenCalledWith('19')
  fireEvent.click(screen.getByText('Kapitel 19'))
  expect(jump).toHaveBeenCalledWith('19')
  expect(button).toHaveFocus()
  fireEvent.click(button)
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(button).toHaveAttribute('aria-expanded', 'false')
  fireEvent.click(button)
  fireEvent.pointerDown(document.body)
  expect(button).toHaveAttribute('aria-expanded', 'false')
})
