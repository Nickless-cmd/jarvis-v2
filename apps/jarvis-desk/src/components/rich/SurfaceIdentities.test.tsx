import { afterEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { SurfaceIdentities } from './SurfaceIdentities'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ apiFetch }))
const config = { apiBaseUrl: 'http://example.test', authToken: 'fixture' } // noqa: literal-credential
const surface = 'a'.repeat(32)

afterEach(() => { apiFetch.mockReset() })

it('requests IDs only on a user gesture and removes them when hidden', async () => {
  apiFetch.mockResolvedValueOnce({ surfaces: [{ surface_id: surface, revision: 1 }] })
  render(<SurfaceIdentities config={config} sessionId="session" runId="run" />)
  expect(apiFetch).not.toHaveBeenCalled()
  expect(screen.queryByText(surface)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Vis flade-ID’er' }))
  expect(await screen.findByText(surface)).toBeInTheDocument()
  expect(apiFetch).toHaveBeenCalledWith(config, '/chat/sessions/session/runs/run/surface-identities', { method: 'POST' })
  fireEvent.click(screen.getByRole('button', { name: 'Skjul flade-ID’er' }))
  expect(screen.queryByText(surface)).toBeNull()
})

it('hides the previous disclosure when switching session or account', async () => {
  apiFetch.mockResolvedValueOnce({ surfaces: [{ surface_id: surface, revision: 1 }] })
  const view = render(<SurfaceIdentities config={config} sessionId="session" runId="run" />)
  fireEvent.click(screen.getByRole('button', { name: 'Vis flade-ID’er' }))
  expect(await screen.findByText(surface)).toBeInTheDocument()
  view.rerender(<SurfaceIdentities config={{ ...config, authToken: 'other' }} sessionId="other" runId="run" />) // noqa: literal-credential
  expect(screen.queryByText(surface)).toBeNull()
  expect(apiFetch).toHaveBeenCalledTimes(1)
})

it('shows only a neutral message on rejection', async () => {
  apiFetch.mockRejectedValueOnce(new Error(surface))
  render(<SurfaceIdentities config={config} sessionId="session" runId="run" />)
  fireEvent.click(screen.getByRole('button', { name: 'Vis flade-ID’er' }))
  expect(await screen.findByText('Flade-ID’er er ikke tilgængelige.')).toBeInTheDocument()
  expect(screen.queryByText(surface)).toBeNull()
})
