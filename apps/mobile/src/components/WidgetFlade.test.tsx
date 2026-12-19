import { render } from '@testing-library/react-native'
import { WidgetFlade, dokumentets_egen, MAX_WIDGET_BYTES, medMobilViewport, WidgetPrompt } from './WidgetFlade'

/**
 * WidgetFlade er FAIL-CLOSED (samme kontrakt som desk' WidgetBlock, raekke 21):
 * der monteres ingen WebView, saa laenge den native navigations- og
 * netvaerksgraense ikke er bevist. De tidligere tests forventede WebView-flag,
 * hoejde-script og prompt-bro og var foraeldede — de maalte den afviklede vej.
 * Disse tests fastlaaser kontrakten: ingen WebView, ingen bro, og fladen siger det.
 */

const UTILGAENGELIG = 'Widget er midlertidigt utilgængelig.'

describe('WidgetFlade er fail-closed', () => {
  it('monterer ingen WebView og siger det frem for at staa tomt', async () => {
    const screen = await render(<WidgetFlade html="<p>hej</p>" titel="proeve" />)
    expect(screen.queryByTestId('widget-webview')).toBeNull()
    expect(screen.getByText(UTILGAENGELIG)).toBeTruthy()
  })

  it('viser den samme sikre tilstand for tomt, gyldigt og for stort dokument', async () => {
    for (const html of ['', '<p>hej</p>', '<!doctype html><html><body>x</body></html>', 'x'.repeat(MAX_WIDGET_BYTES + 1)]) {
      const screen = await render(<WidgetFlade html={html} />)
      expect(screen.getByText(UTILGAENGELIG)).toBeTruthy()
      expect(screen.queryByTestId('widget-webview')).toBeNull()
      await screen.unmount()
    }
  })

  it('har ingen expand-knap, ingen tilstandslinje og ingen prompt-kanal', async () => {
    const send = jest.fn()
    const screen = await render(
      <WidgetPrompt.Provider value={send}>
        <WidgetFlade html="<p>hej</p>" titel="Tabel" />
      </WidgetPrompt.Provider>,
    )
    expect(screen.queryByTestId('widget-expand')).toBeNull()
    expect(screen.queryByTestId('widget-tilstand')).toBeNull()
    expect(send).not.toHaveBeenCalled()
  })
})

describe('medMobilViewport', () => {
  it('laegger viewport i et gammelt komplet dokument', () => {
    const d = medMobilViewport('<html><head><title>x</title></head><body>x</body></html>')
    expect(d).toContain('name="viewport"')
    expect(d).toContain('maximum-scale=5')
  })

  it('fordobler ikke viewporten i nye dokumenter', () => {
    const d = medMobilViewport('<html><head><meta name="viewport" content="width=device-width"></head></html>')
    expect(d.match(/name="viewport"/gi)).toHaveLength(1)
  })
})

describe('dokumentets_egen', () => {
  it('slipper dokumentet igennem — uanset hvor mange gange den spoerges', () => {
    for (let i = 0; i < 5; i++) {
      expect(dokumentets_egen('about:blank')).toBe(true)
    }
    expect(dokumentets_egen('data:text/html;base64,PGh0bWw+')).toBe(true)
    expect(dokumentets_egen('')).toBe(true)
    expect(dokumentets_egen(undefined)).toBe(true)
  })

  it('afviser enhver vej UD af sandkassen', () => {
    for (const u of [
      'https://api.srvlab.dk/attachments/media/abc',
      'http://10.0.0.39/',
      'file:///data/data/dk.srvlab.jarvis.mobile/',
      'intent://scan/#Intent;scheme=zxing;end',
      'javascript:alert(1)',
      'content://media/external/images/1',
    ]) {
      expect(dokumentets_egen(u)).toBe(false)
    }
  })

  it('store bogstaver maa ikke smutte udenom', () => {
    expect(dokumentets_egen('HTTPS://api.srvlab.dk/')).toBe(false)
    expect(dokumentets_egen('About:Blank')).toBe(true)
  })
})
