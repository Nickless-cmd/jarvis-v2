import { act, fireEvent, render } from '@testing-library/react-native'
import { WidgetFlade } from './WidgetFlade'
let mockFrame: (r: unknown) => void
let mockStatus: (s: string) => void
const mockAbort = jest.fn()
jest.mock('../lib/widgetLive', () => ({
  ...jest.requireActual('../lib/widgetLive'),
  streamWidgetLive: (_config: unknown, _source: string, _instance: string, frame: (r: unknown) => void, status: (s: string) => void) => {
    mockFrame = frame; mockStatus = status
    return { abort: mockAbort }
  },
}))
it('shows stale status inline and fullscreen, retaining it until a live frame arrives', async () => {
  const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script><p>Data</p>'
  const screen = await render(<WidgetFlade html={html} config={{ apiBaseUrl: 'https://api.test' } as never} />)
  await act(async () => mockStatus('afbrudt'))
  expect(screen.getByTestId('widget-live-stale')).toBeTruthy()
  await fireEvent.press(screen.getByTestId('widget-expand'))
  expect(screen.getByTestId('widget-fullscreen-live-stale')).toBeTruthy()
  await act(async () => mockStatus('forbundet'))
  expect(screen.getByTestId('widget-live-stale')).toBeTruthy()
  await act(async () => mockFrame({ kilde: 'system', epoch: 'boot', revision: 1, type: 'heartbeat' }))
  expect(screen.queryByTestId('widget-live-stale')).toBeNull()
  expect(screen.queryByTestId('widget-fullscreen-live-stale')).toBeNull()
  await screen.unmount()
  expect(mockAbort).toHaveBeenCalled()
})
it('removes live webviews on revocation or logout', async () => {
  const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script>'
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' } as never
  const screen = await render(<WidgetFlade html={html} config={config} attachmentId="a1" />)
  expect(screen.getByTestId('widget-webview')).toBeTruthy()
  await act(async () => mockStatus('revoked'))
  expect(screen.queryByTestId('widget-webview')).toBeNull()
  await screen.unmount()
  const second = await render(<WidgetFlade html={html} config={config} attachmentId="a1" />)
  await second.rerender(<WidgetFlade html={html} config={undefined} attachmentId="a1" />)
  expect(second.queryByTestId('widget-webview')).toBeNull()
})
