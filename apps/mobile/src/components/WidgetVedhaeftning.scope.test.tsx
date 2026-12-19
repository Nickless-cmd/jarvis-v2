import { render } from '@testing-library/react-native'
import { WidgetVedhaeftning } from './WidgetVedhaeftning'

const mockDownload = jest.fn()
jest.mock('../lib/protectedTransport', () => ({
  downloadProtected: (...args: unknown[]) => mockDownload(...args),
}))
jest.mock('../state/AuthContext', () => ({
  useAuth: () => ({ config: { apiBaseUrl: 'https://api.test', authToken: 'same-token' } }),
}))

it('er fail-closed: henter intet dokument og monterer ingen flade', async () => {
  const view = await render(<WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a1' }} />)
  expect(view.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
  expect(mockDownload).not.toHaveBeenCalled()
})

it('never sends a bearer to an external widget URL', async () => {
  const view = await render(
    <WidgetVedhaeftning blok={{ type: 'file', attachment_id: 'a1', url: 'https://evil.example/steal' }} />,
  )
  expect(view.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
  expect(mockDownload).not.toHaveBeenCalled()
})
