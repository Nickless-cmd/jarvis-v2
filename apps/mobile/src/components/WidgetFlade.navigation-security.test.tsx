import { render } from '@testing-library/react-native'
import { WidgetFlade, WidgetPrompt } from './WidgetFlade'
const mockStream = jest.fn()
jest.mock('../lib/widgetLive', () => ({ ...jest.requireActual('../lib/widgetLive'), streamWidgetLive: (...args: unknown[]) => mockStream(...args) }))
it('does not open a live stream or accept prompts from a navigable WebView', async () => {
  const prompt = jest.fn()
  const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script>'
  const screen = await render(<WidgetPrompt.Provider value={prompt}><WidgetFlade html={html} config={{ apiBaseUrl: 'https://api.test' } as never} /></WidgetPrompt.Provider>)
  expect(mockStream).not.toHaveBeenCalled()
  expect(screen.queryByTestId('widget-webview')).toBeNull()
  expect(prompt).not.toHaveBeenCalled()
})
