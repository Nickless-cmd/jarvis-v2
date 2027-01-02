import { fetchSessionDocuments } from './chatDocuments'
import { apiFetch } from './apiClient'

jest.mock('./apiClient', () => ({ apiFetch: jest.fn() }))
const mockFetch = apiFetch as jest.Mock
const config = { apiBaseUrl: 'https://api.example/', authToken: 'token' }

afterEach(() => jest.clearAllMocks())

it('henter samtale-dokumenter med id, titel og version', async () => {
  mockFetch.mockResolvedValueOnce({ documents: [
    { id: 'doc1', title: 'Plan', version: 3, updated_at: '2026-12-30T00:00:00Z' },
    { title: 'uden id' },
  ] })
  const docs = await fetchSessionDocuments(config as never, 'chat 1')
  expect(mockFetch).toHaveBeenCalledWith(config, '/chat/sessions/chat%201/documents')
  expect(docs).toEqual([{ id: 'doc1', title: 'Plan', version: 3, updatedAt: '2026-12-30T00:00:00Z' }])
})

it('uventet svar er en fejl, ikke en tom liste', async () => {
  mockFetch.mockResolvedValueOnce({})
  await expect(fetchSessionDocuments(config as never, 'chat1')).rejects.toThrow('Uventet svar')
})
