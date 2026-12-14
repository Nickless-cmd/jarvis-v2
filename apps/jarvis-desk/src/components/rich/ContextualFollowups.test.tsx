import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { ContextualFollowups } from './ContextualFollowups'
import { apiFetch } from '../../lib/api'
vi.mock('../../lib/api', () => ({ apiFetch: vi.fn() }))
const config = { apiBaseUrl: 'https://example.test', authToken: 'test' }
const data = { id: 'choice', message_id: 'answer', suggestions: ['Vis tests'] }
beforeEach(() => vi.resetAllMocks())
it('does not fetch when disabled or working', () => {
  const { rerender } = render(<ContextualFollowups config={config} sessionId="s" enabled={false} busy={false} onSend={vi.fn()} />)
  rerender(<ContextualFollowups config={config} sessionId="s" enabled busy onSend={vi.fn()} />)
  expect(apiFetch).not.toHaveBeenCalled()
})
it('claims once and sends an ordinary visible user message', async () => {
  const send = vi.fn()
  let finish!: (v: unknown) => void
  vi.mocked(apiFetch).mockResolvedValueOnce(data).mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  render(<ContextualFollowups config={config} sessionId="s" enabled busy={false} onSend={send} />)
  const button = await screen.findByRole('button', { name: 'Vis tests' })
  fireEvent.click(button); fireEvent.click(button)
  expect(apiFetch).toHaveBeenCalledTimes(2)
  await act(async () => finish({ status: 'ok', text: 'Vis tests' }))
  expect(send).toHaveBeenCalledTimes(1)
  expect(send).toHaveBeenCalledWith('Vis tests')
})
it('never sends a pending choice into another session', async () => {
  const send = vi.fn()
  let finish!: (v: unknown) => void
  vi.mocked(apiFetch).mockResolvedValueOnce(data).mockImplementationOnce(() => new Promise(resolve => { finish = resolve })).mockResolvedValueOnce({ suggestions: [] })
  const { rerender } = render(<ContextualFollowups config={config} sessionId="s" enabled busy={false} onSend={send} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Vis tests' }))
  rerender(<ContextualFollowups config={config} sessionId="other" enabled busy={false} onSend={send} />)
  await act(async () => finish({ status: 'ok', text: 'Vis tests' }))
  expect(send).not.toHaveBeenCalled()
})
it('allows editing and submits the edited ordinary message', async () => {
  const send = vi.fn()
  vi.mocked(apiFetch).mockResolvedValueOnce(data).mockResolvedValueOnce({ status: 'ok', text: 'Vis tests' })
  render(<ContextualFollowups config={config} sessionId="s" enabled busy={false} onSend={send} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Rediger forslag: Vis tests' }))
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Vis kun de fejlede tests' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(send).toHaveBeenCalledWith('Vis kun de fejlede tests'))
})
