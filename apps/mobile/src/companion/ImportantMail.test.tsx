import { randomUUID } from 'node:crypto'
import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { AppState } from 'react-native'
import { apiFetch } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'
import { ImportantMail } from './ImportantMail'

let mockConfig: ApiConfig | null
jest.mock('../state/AuthContext', () => ({ useAuthOptional: () => ({ config: mockConfig }) }))
jest.mock('../lib/apiClient', () => ({ apiFetch: jest.fn() }))
jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ bottom: 0, top: 0, left: 0, right: 0 }),
}))
jest.mock('../lib/permissionRequests', () => ({}))

const before = AppState.currentState
const fetch = jest.mocked(apiFetch)
const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
const data = { items: [{ id: 'a12', subject: 'Tjek bilag', sender: 'Testnavn', received_ms: 0 }] }

beforeEach(() => {
  AppState.currentState = 'active'
  mockConfig = config
  fetch.mockReset()
})
afterEach(() => { AppState.currentState = before })

it('henter kun til en aktiv, indlogget forside og viser intet uden vigtige mails', async () => {
  const view = await render(<ImportantMail active={false} onDraft={jest.fn()} />)
  mockConfig = null
  await view.rerender(<ImportantMail active onDraft={jest.fn()} />)
  expect(fetch).not.toHaveBeenCalled()
  fetch.mockResolvedValueOnce({ items: [] })
  mockConfig = config
  await view.rerender(<ImportantMail active onDraft={jest.fn()} />)
  expect(fetch).toHaveBeenCalledWith(config, '/companion/gmail/important')
  expect(view.toJSON()).toBeNull()
})

it('viser kun emnet på forsiden og opretter kun en kladde efter et udtrykkeligt tryk', async () => {
  fetch.mockResolvedValueOnce(data)
  const draft = jest.fn()
  const view = await render(<ImportantMail active onDraft={draft} />)
  await view.findByText('Tjek bilag')
  expect(view.queryByText('Testnavn')).toBeNull()
  await fireEvent.press(view.getByText('1 vigtig mail'))
  expect(draft).not.toHaveBeenCalled()
  await fireEvent.press(await view.findByText('Testnavn'))
  expect(draft).toHaveBeenCalledWith(expect.stringContaining('a12'))
  expect(draft.mock.calls[0][0]).not.toMatch(/Tjek bilag|Testnavn/)
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('ignorerer forsinkede svar fra tidligere konto og skjuler data efter afbrydelse', async () => {
  let finish!: (value: unknown) => void
  fetch.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  fetch.mockResolvedValueOnce({ items: [{ ...data.items[0], subject: 'Ny konto' }] })
  fetch.mockResolvedValueOnce({ items: [] })
  const view = await render(<ImportantMail active onDraft={jest.fn()} />)
  mockConfig = { ...config, authToken: randomUUID(), localUserId: 'other' }
  await view.rerender(<ImportantMail active onDraft={jest.fn()} />)
  await view.findByText('Ny konto')
  await act(async () => finish(data))
  expect(view.queryByText('Tjek bilag')).toBeNull()
  await fireEvent.press(view.getByText('1 vigtig mail'))
  await fireEvent.press(await view.findByText('Opdatér'))
  await waitFor(() => expect(view.toJSON()).toBeNull())
})
