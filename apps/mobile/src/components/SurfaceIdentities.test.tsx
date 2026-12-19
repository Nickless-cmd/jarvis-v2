import { act, fireEvent, render } from '@testing-library/react-native'
import { SurfaceIdentities } from './SurfaceIdentities'
import { apiFetch } from '../lib/apiClient'

jest.mock('../lib/apiClient', () => ({ apiFetch: jest.fn() }))
const fetchMock = jest.mocked(apiFetch)
const config = { apiBaseUrl: 'http://example.test', authToken: 'fixture' } // noqa: literal-credential
const identity = 'a'.repeat(32)

afterEach(() => { fetchMock.mockReset() })

it('discloses a surface only after the user requests it and hides it on demand', async () => {
  fetchMock.mockResolvedValueOnce({ surfaces: [{ surface_id: identity, revision: 1 }] })
  const screen = await render(<SurfaceIdentities config={config} sessionId="session" runId="run" />)
  expect(fetchMock).not.toHaveBeenCalled()
  expect(screen.queryByText(identity, { exact: false })).toBeNull()
  await act(async () => { fireEvent.press(screen.getByText('Vis flade-ID’er')) })
  expect(screen.getByText(`Flade ${identity}, revision 1`)).toBeTruthy()
  expect(fetchMock).toHaveBeenCalledWith(config, '/chat/sessions/session/runs/run/surface-identities', { method: 'POST' })
  await act(async () => { fireEvent.press(screen.getByText('Skjul flade-ID’er')) })
  expect(screen.queryByText(identity, { exact: false })).toBeNull()
})

it('keeps the ID hidden if access is rejected', async () => {
  fetchMock.mockRejectedValueOnce(new Error(identity))
  const screen = await render(<SurfaceIdentities config={config} sessionId="session" runId="run" />)
  await act(async () => { fireEvent.press(screen.getByText('Vis flade-ID’er')) })
  expect(screen.getByText('Flade-ID’er er ikke tilgængelige.')).toBeTruthy()
  expect(screen.queryByText(identity, { exact: false })).toBeNull()
})
