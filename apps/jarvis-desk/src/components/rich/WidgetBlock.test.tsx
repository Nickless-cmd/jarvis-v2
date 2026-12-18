import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { WidgetBlock, WidgetPrompt, medNonce } from './WidgetBlock'

/**
 * Acceptkrav 21 (HTML sandbox fail-closed).
 *
 * `WidgetBlock` er bevidst fail-closed: ingen iframe monteres, så længe
 * navigations- og netværksisolation ikke er bevist. De tidligere 21 tests
 * forventede iframe/sandbox/srcdoc/højde-bro/sendPrompt-bro og var FORÆLDEDE
 * (de testede den afviklede iframe-vej, ikke en regression). De er erstattet
 * her af tests der fastlåser den faktiske kontrakt: for HVER tidligere
 * inputklasse monteres ingen iframe, intet hentes, og ingen besked fra et
 * vindue når `onPrompt`.
 *
 * Kun den rene `medNonce`-hjælper er stadig en selvstændig enhed.
 */

const config = { apiBaseUrl: 'https://api.test/', authToken: 'hemmelig-token' } as never
const FEJLTEKST = 'Widget er midlertidigt utilgængelig.'

let hent: ReturnType<typeof vi.fn>
vi.mock('../../lib/api', () => ({
  fetchBlobWithAuth: (...a: unknown[]) => hent(...a),
}))

function blob(html: string, size?: number) {
  return { size: size ?? html.length, text: async () => html } as unknown as Blob
}

beforeEach(() => { hent = vi.fn().mockResolvedValue(blob('<p>hej</p>')) })
afterEach(() => {
  vi.restoreAllMocks()
  delete (window as unknown as Record<string, unknown>).jarvisDesk
})

async function tom() { await new Promise((r) => setTimeout(r, 0)) }

function ingenIframe(container: HTMLElement) {
  expect(container.querySelector('iframe')).toBeNull()
  expect(document.querySelector('iframe')).toBeNull()
  expect(container.innerHTML).not.toMatch(/srcdoc|sandbox|<script/i)
  expect(container.innerHTML).not.toContain('hemmelig-token')
}

describe('WidgetBlock er fail-closed (række 21)', () => {
  it.each([
    ['gyldig reference', { attachment_id: 'a1', filename: 'w.html' }],
    ['uden reference', { filename: 'w.html' }],
    ['anden reference', { attachment_id: 'a-9', filename: 'w.html' }],
    ['med live-deskriptor', { attachment_id: 'a1', filename: 'w.html', live: { source: 'x' } }],
  ])('%s: ingen iframe, status-tekst i stedet', async (_navn, block) => {
    const { container } = render(<WidgetBlock block={block as never} config={config} />)
    await tom()
    expect(screen.getByRole('status')).toHaveTextContent(FEJLTEKST)
    ingenIframe(container)
  })

  it('henter ikke dokumentet — hverken /media/-stien eller sessions-registret', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    await tom()
    expect(hent).not.toHaveBeenCalled()
  })

  it('et for stort dokument eller en hentefejl kan ikke åbne en iframe', async () => {
    hent = vi.fn().mockResolvedValue(blob('<p>x</p>', 2 * 1024 * 1024))
    const a = render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    await tom()
    ingenIframe(a.container)
    a.unmount()
    hent = vi.fn().mockRejectedValue(new Error('403'))
    const b = render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    await tom()
    ingenIframe(b.container)
    expect(screen.getByRole('status')).toHaveTextContent(FEJLTEKST)
  })

  it('en nonce-bro i main åbner ikke for en iframe og kaldes ikke', async () => {
    const widgetNonce = vi.fn().mockResolvedValue('N1')
    ;(window as unknown as Record<string, unknown>).jarvisDesk = { widgetNonce }
    const { container } = render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    await tom()
    ingenIframe(container)
    expect(widgetNonce).not.toHaveBeenCalled()
  })

  it('en server-/vedhæftningsskift efterlader stadig ingen iframe', async () => {
    const v = render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    v.rerender(<WidgetBlock block={{ attachment_id: 'a2', filename: 'w.html' }} config={{ apiBaseUrl: 'https://two.example/', authToken: 't' } as never} />)
    await tom()
    ingenIframe(v.container)
  })

  it('højde- og prompt-beskeder fra vinduer ændrer intet og når aldrig onPrompt', async () => {
    const set: string[] = []
    const { container } = render(
      <WidgetPrompt.Provider value={(t) => { set.push(t) }}>
        <WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />
      </WidgetPrompt.Provider>,
    )
    const foer = container.innerHTML
    for (const data of [
      { type: 'jarvis-widget-prompt', tekst: 'sorter', maerke: '[fra widget «Tabel»]' },
      { type: 'jarvis-widget-prompt', tekst: 'x', maerke: '[fra widget]' },
      { type: 'jarvis-widget-hoejde', hoejde: 999 },
    ]) {
      window.dispatchEvent(new MessageEvent('message', { data, source: window as unknown as MessageEventSource }))
    }
    await tom()
    expect(set).toEqual([])
    expect(container.innerHTML).toBe(foer)
    ingenIframe(container)
  })
})

describe('medNonce (ren hjælper)', () => {
  it('sætter noncen på HVERT script', () => {
    const dok = '<html><head><script>a()</script></head><body><script>b()</script></body></html>'
    const ud = medNonce(dok, 'N1+/=')
    expect(ud).toContain('<script nonce="N1+/=">a()</script>')
    expect(ud).toContain('<script nonce="N1+/=">b()</script>')
  })

  it('lader dokumentet stå urørt uden nonce', () => {
    const dok = '<script>a()</script>'
    expect(medNonce(dok, '')).toBe(dok)
  })
})
