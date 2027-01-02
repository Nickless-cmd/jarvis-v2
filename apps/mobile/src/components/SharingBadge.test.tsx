import { act, render } from '@testing-library/react-native'
import { SharingBadge } from './SharingBadge'
import { apiFetch } from '../lib/apiClient'

const mockConfig = { apiBaseUrl: 'https://api.example/', authToken: 'token' }
jest.mock('../state/AuthContext', () => ({ useAuth: () => ({ config: mockConfig }) }))
jest.mock('../lib/apiClient', () => ({ apiFetch: jest.fn() }))
const mockFetch = apiFetch as jest.Mock

afterEach(() => { jest.useRealTimers(); jest.clearAllMocks() })

it('hentet null -> objekt -> null crasher ikke (hooks ubetingede)', async () => {
  mockFetch.mockResolvedValueOnce({ visibility: 'shared', expires_at: null,
    recipients: [{ user_id: 'bjoern', expires_at: null }] })
  const view = await render(<SharingBadge documentId="doc1" />)
  await act(async () => { await Promise.resolve() })
  expect(view.queryByText(/bjoern/)).toBeTruthy()
  mockFetch.mockRejectedValueOnce(new Error('nede'))
  await view.rerender(<SharingBadge documentId="doc2" />)
  await act(async () => { await Promise.resolve() })
  expect(view.queryByText(/bjoern/)).toBeNull()
})

it('to udloeb i traek: timeren genbestilles efter foerste tick', async () => {
  jest.useFakeTimers({ doNotFake: ['setImmediate', 'nextTick', 'queueMicrotask'] })
  const nu = new Date('2026-12-29T17:00:00Z')
  jest.setSystemTime(nu)
  const sharing = { visibility: 'shared' as const, expires_at: null, recipients: [
    { user_id: 'a', expires_at: new Date(nu.getTime() + 1000).toISOString() },
    { user_id: 'b', expires_at: new Date(nu.getTime() + 3000).toISOString() }] }
  const view = await render(<SharingBadge sharing={sharing} />)
  expect(view.queryByText(/Delt med a/)).toBeTruthy()
  await act(async () => { jest.advanceTimersByTime(1100); await Promise.resolve() })
  expect(view.queryByText(/Delt med b/)).toBeTruthy()
  expect(view.queryByText(/Delt med a/)).toBeNull()
  await act(async () => { jest.advanceTimersByTime(2100); await Promise.resolve() })
  expect(view.queryByText(/udløbet, adgang lukket/)).toBeTruthy()
})

it("dokumentskift: B viser ikke A status, mens B hentes", async () => {
  mockFetch.mockResolvedValueOnce({ visibility: 'shared', expires_at: null,
    recipients: [{ user_id: 'A', expires_at: null }] })
  const view = await render(<SharingBadge documentId="docA" />)
  await act(async () => { await Promise.resolve() })
  expect(view.queryByText(/Delt med A/)).toBeTruthy()
  mockFetch.mockReturnValueOnce(new Promise(() => {}))
  await view.rerender(<SharingBadge documentId="docB" />)
  expect(view.queryByText(/Delt med A/)).toBeNull()
  await view.rerender(<SharingBadge />)
  expect(view.queryByText(/Delt med A/)).toBeNull()
})

it('leveret sharing-status hentes ikke igen fra serveren', async () => {
  const sharing = { visibility: 'private' as const, expires_at: null, recipients: [] }
  const view = await render(<SharingBadge sharing={sharing} documentId="doc1" />)
  expect(view.queryByText(/Privat/)).toBeTruthy()
  expect(mockFetch).not.toHaveBeenCalled()
})
