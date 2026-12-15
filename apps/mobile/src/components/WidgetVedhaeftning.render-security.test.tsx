import { render } from '@testing-library/react-native'
import { WidgetVedhaeftning } from './WidgetVedhaeftning'
const mockDownload = jest.fn()
jest.mock('../lib/protectedTransport', () => ({ downloadProtected: (...args: unknown[]) => mockDownload(...args) }))
jest.mock('../state/AuthContext', () => ({ useAuth: () => ({ config: { apiBaseUrl: 'https://api.test', authToken: 'secret' } }) }))
it('does not fetch widget HTML while rendering is unavailable', async () => {
  const view = await render(<WidgetVedhaeftning blok={{ attachment_id: 'a1' }} />)
  expect(view.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
  expect(mockDownload).not.toHaveBeenCalled()
})
