import { beforeEach, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RoutinePauseApproval } from './RoutinePauseApproval'
import { apiFetch } from '../../lib/api'

vi.mock('../../lib/api', () => ({ apiFetch: vi.fn() }))

const config = { apiBaseUrl: 'https://example.test', authToken: 'test-token' }
const approvalId = 'rpa-' + 'a'.repeat(32)
const surface = { approval_id: approvalId, revision: 1, name: 'Daglig plan', action: 'pause' }
beforeEach(() => { vi.mocked(apiFetch).mockReset() })

it('revalidates before display and submits the fixed decision once', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce(surface).mockResolvedValueOnce({ status: 'delivered' })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  expect(await screen.findByText(/Daglig plan/)).toBeInTheDocument()
  await userEvent.dblClick(screen.getByRole('button', { name: /godkend/i }))
  expect(await screen.findByText(/Rutinen er sat på pause/)).toBeInTheDocument()
  expect(apiFetch).toHaveBeenCalledTimes(2)
  expect(vi.mocked(apiFetch).mock.calls[1]?.[2]).toMatchObject({ method: 'POST', body: { approved: true, revision: 1 }, retries: 0 })
})

it('hides the name when revalidation fails and never submits', async () => {
  vi.mocked(apiFetch).mockRejectedValue(new Error('private-error'))
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  expect(await screen.findByText(/ikke længere tilgængelig/)).toBeInTheDocument()
  expect(screen.queryByText(/Daglig plan/)).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
})

it('does not retry or display raw errors after an unknown decision outcome', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce(surface).mockRejectedValueOnce(new Error('private-error'))
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  await userEvent.click(await screen.findByRole('button', { name: /godkend/i }))
  expect(await screen.findByText(/Resultatet er ukendt/)).toBeInTheDocument()
  expect(screen.queryByText(/private-error/)).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
  expect(apiFetch).toHaveBeenCalledTimes(2)
})

it('restores a verified completed pause without another decision after reload', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce({ ...surface, status: 'delivered', current_paused: true })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  expect(await screen.findByText(/Rutinen er sat på pause/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
  expect(apiFetch).toHaveBeenCalledTimes(1)
})

it('reports a historical pause accurately if the routine changed afterwards', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce({ ...surface, status: 'delivered', current_paused: false })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  expect(await screen.findByText(/Pause blev gennemført tidligere/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

it('revalidates a delivered receipt after the routine changes while mounted', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce(surface).mockResolvedValueOnce({ status: 'delivered' })
    .mockResolvedValueOnce({ ...surface, status: 'delivered', current_paused: false })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  await userEvent.click(await screen.findByRole('button', { name: /godkend/i }))
  expect(await screen.findByText(/Rutinen er sat på pause/)).toBeInTheDocument()
  window.dispatchEvent(new Event('focus'))
  expect(await screen.findByText(/Pause blev gennemført tidligere/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

it('cannot reopen a decision when an earlier pending read arrives late', async () => {
  let finish!: (value: typeof surface) => void
  vi.mocked(apiFetch).mockResolvedValueOnce(surface)
    .mockImplementationOnce(() => new Promise(resolve => { finish = resolve as typeof finish }))
    .mockResolvedValueOnce({ status: 'delivered' })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  const button = await screen.findByRole('button', { name: /godkend/i })
  window.dispatchEvent(new Event('focus'))
  await userEvent.click(button)
  expect(await screen.findByText(/Rutinen er sat på pause/)).toBeInTheDocument()
  await act(async () => { finish(surface) })
  expect(screen.getByText(/Rutinen er sat på pause/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

it('restores a verified denial without another decision after reload', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce({ ...surface, status: 'denied' })
  render(<RoutinePauseApproval config={config} approvalId={approvalId} revision={1} name="Daglig plan" />)
  expect(await screen.findByText(/Pause blev afvist/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
  expect(apiFetch).toHaveBeenCalledTimes(1)
})
