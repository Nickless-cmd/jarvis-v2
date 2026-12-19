import * as FileSystem from 'expo-file-system/legacy'
import { NativeModules, Platform } from 'react-native'
import { render, waitFor } from '@testing-library/react-native'
import { WidgetVedhaeftning } from './WidgetVedhaeftning'

let mockConfig = { apiBaseUrl: 'https://one.example/', authToken: 'same-token' }
jest.mock('../state/AuthContext', () => ({ useAuth: () => ({ config: mockConfig }) }))
jest.mock('./WidgetFlade', () => {
  const { Text } = require('react-native')
  return { MAX_WIDGET_BYTES: 512 * 1024, WidgetFlade: ({ html }: { html: string }) => <Text>{html}</Text> }
})

it('hides the old document immediately on server or attachment change', async () => {
  jest.replaceProperty(Platform, 'OS', 'android')
  const fetchMock = jest.fn().mockResolvedValueOnce('file:///cache/widget')
  NativeModules.ProtectedMediaTransport = { download: fetchMock }
  ;(FileSystem.readAsStringAsync as jest.Mock).mockResolvedValue('private first document')
  const view = await render(<WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a1' }} />)
  await waitFor(() => expect(view.getByText('private first document')).toBeTruthy())
  fetchMock.mockImplementation(() => new Promise(() => {}))
  mockConfig = { apiBaseUrl: 'https://two.example/', authToken: 'same-token' }
  await view.rerender(<WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a1' }} />)
  expect(view.queryByText('private first document')).toBeNull()
  mockConfig = { apiBaseUrl: 'https://one.example/', authToken: 'same-token' }
  await view.rerender(<WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a2' }} />)
  expect(view.queryByText('private first document')).toBeNull()

})

it('never sends a bearer to an external widget URL', async () => {
  mockConfig = { apiBaseUrl: 'https://one.example/', authToken: 'same-token' }
  jest.replaceProperty(Platform, 'OS', 'android')
  const fetchMock = jest.fn()
  NativeModules.ProtectedMediaTransport = { download: fetchMock }
  await render(<WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a1', url: 'https://evil.example/steal' }} />)
  expect(fetchMock).not.toHaveBeenCalled()

})
