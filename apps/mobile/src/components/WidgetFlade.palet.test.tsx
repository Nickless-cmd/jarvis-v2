import { act, render } from '@testing-library/react-native'
import { WidgetFlade } from './WidgetFlade'
import * as ThemeContext from '../theme/ThemeContext'

// Paastaar paa ARGUMENTET der sendes ind i dokumentet via WebView.postMessage —
// ikke paa at en streng staar i kilden.
const post = () => ((global as unknown as { __webViewPost?: Record<string, string[]> }).__webViewPost ?? {})

describe('WidgetFlade — palet ind i dokumentet', () => {
  beforeEach(() => { (global as unknown as { __webViewPost?: unknown }).__webViewPost = {} })
  afterEach(() => jest.restoreAllMocks())

  it('sender den VALGTE accent (lilla, moerk) efter load', async () => {
    jest.spyOn(ThemeContext, 'useTheme').mockReturnValue(ThemeContext.buildTheme('dark', 'lilla', 'dark'))
    const screen = await render(<WidgetFlade html="<p>x</p>" titel="t" />)
    const wv = screen.getByTestId('widget-webview')
    await act(async () => { (wv.props as { onLoadEnd: () => void }).onLoadEnd() })
    const sendt = post()['widget-webview']
    expect(sendt?.length).toBeGreaterThan(0)
    const besked = JSON.parse(sendt![sendt!.length - 1]!)
    expect(besked.type).toBe('jarvis-palet')
    expect(besked.vaerdier['--accent']).toBe('#A07FEB')
    expect(besked.vaerdier['--on-accent']).toBeDefined()
    expect(Object.keys(besked.vaerdier).sort()).toEqual(
      ['--accent', '--accent-text', '--bg', '--bg-2', '--fg', '--fg-2', '--line', '--on-accent'],
    )
  })

  it('lyst tema + rav sender raven og lys-temaets accenttekst', async () => {
    jest.spyOn(ThemeContext, 'useTheme').mockReturnValue(ThemeContext.buildTheme('light', 'rav', 'light'))
    await render(<WidgetFlade html="<p>x</p>" titel="t" />)
    const sendt = post()['widget-webview']!
    const besked = JSON.parse(sendt[sendt.length - 1]!)
    expect(besked.vaerdier['--accent']).toBe('#E8A33D')
    expect(besked.vaerdier['--accent-text']).not.toBe('#E8A33D')
  })
})
