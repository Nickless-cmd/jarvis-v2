import { render } from '@testing-library/react-native'
import { WidgetFlade } from './WidgetFlade'

const mockAbort = jest.fn()
const mockStream = jest.fn()
jest.mock('../lib/widgetLive', () => ({
  ...jest.requireActual('../lib/widgetLive'),
  streamWidgetLive: (...args: unknown[]) => {
    mockStream(...args)
    return { abort: mockAbort }
  },
}))

it('starter ingen live-stroem og monterer ingen WebView (fail-closed)', async () => {
  const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script><p>Data</p>'
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' } as never
  const screen = await render(<WidgetFlade html={html} config={config} attachmentId="a1" />)
  expect(screen.queryByTestId('widget-webview')).toBeNull()
  expect(screen.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
  expect(mockStream).not.toHaveBeenCalled()
  await screen.unmount()
  expect(mockAbort).not.toHaveBeenCalled()
})
