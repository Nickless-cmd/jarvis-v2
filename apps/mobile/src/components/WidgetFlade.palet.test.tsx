import { render } from '@testing-library/react-native'
import { WidgetFlade } from './WidgetFlade'
import * as ThemeContext from '../theme/ThemeContext'

// WidgetFlade er fail-closed: der monteres ingen WebView, saa der findes ingen
// postMessage-kanal at sende en palet ind i. Palet-koden er derfor ikke i spil —
// og fladen skal sige det, ikke staa tom.
describe('WidgetFlade — palet naar WebView ikke monteres', () => {
  beforeEach(() => { (global as unknown as { __webViewPost?: unknown }).__webViewPost = {} })
  afterEach(() => jest.restoreAllMocks())

  it('sender ingen palet-besked til en WebView der ikke findes', async () => {
    jest.spyOn(ThemeContext, 'useTheme').mockReturnValue(ThemeContext.buildTheme('dark', 'lilla', 'dark'))
    const screen = await render(<WidgetFlade html="<p>x</p>" titel="t" />)
    expect(screen.queryByTestId('widget-webview')).toBeNull()
    expect(screen.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
    const post = (global as unknown as { __webViewPost?: Record<string, string[]> }).__webViewPost ?? {}
    expect(Object.keys(post)).toEqual([])
  })
})
