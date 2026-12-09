import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { ProactiveOpening } from './ProactiveOpening'
import { apiFetch } from '../../lib/api'
const prefs = vi.hoisted(() => ({ presence_enabled: false }))
vi.mock('../../hooks/useChatFlow', () => ({ useChatFlow: () => ({ state: prefs }) }))
vi.mock('../../lib/api', () => ({ apiFetch: vi.fn() }))
const config = { apiBaseUrl: 'https://example.test', authToken: 'test' }
beforeEach(() => { vi.resetAllMocks(); prefs.presence_enabled = false })
it('does not request a greeting without opt-in', () => {
  render(<ProactiveOpening config={config} />)
  expect(apiFetch).not.toHaveBeenCalled()
})
it('shows a scoped snapshot and can dismiss it', async () => {
  prefs.presence_enabled = true
  vi.mocked(apiFetch).mockResolvedValue({ shown: true, greeting: 'Velkommen tilbage', pending: 2 })
  render(<ProactiveOpening config={config} />)
  expect(await screen.findByText(/2 notifikationer/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Skjul velkomst' }))
  expect(screen.queryByRole('complementary')).toBeNull()
})
it('does not interrupt composition that starts during the request', async () => {
  prefs.presence_enabled = true
  let resolve!: (value: unknown) => void
  vi.mocked(apiFetch).mockImplementation(() => new Promise(done => { resolve = done }))
  render(<><ProactiveOpening config={config} /><input aria-label="Composer" /></>)
  screen.getByRole('textbox').focus()
  await act(async () => resolve({ shown: true, greeting: 'Godmorgen', pending: 0 }))
  expect(screen.queryByRole('complementary')).toBeNull()
})
it('checks a visible return and removes its listeners on unmount', async () => {
  prefs.presence_enabled = true
  vi.mocked(apiFetch).mockResolvedValueOnce({shown:false}).mockResolvedValueOnce({shown:true,greeting:'Velkommen tilbage',pending:1})
  const view=render(<ProactiveOpening config={config} />)
  await act(async () => {})
  await act(async () => window.dispatchEvent(new Event('focus')))
  expect(screen.getByText(/1 notifikationer/)).toBeTruthy()
  view.unmount()
  await act(async () => window.dispatchEvent(new Event('focus')))
  expect(apiFetch).toHaveBeenCalledTimes(2)
})
