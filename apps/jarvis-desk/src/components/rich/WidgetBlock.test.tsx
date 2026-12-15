import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { WidgetBlock, WidgetPrompt, medNonce } from './WidgetBlock'

/**
 * Sandkassen er GRÆNSEN om model-skrevet HTML. De to første tests er derfor de
 * vigtigste i filen: de fejler hvis nogen tilføjer `allow-same-origin` eller
 * peger iframen på en URL i stedet for at lægge dokumentet i `srcdoc`.
 *
 * `allow-scripts` + `allow-same-origin` ophæver tilsammen sandkassen: iframen
 * ville få desks egen origin og kunne læse token, localStorage og DOM.
 */

const config = { apiBaseUrl: 'https://api.test/', authToken: 'hemmelig-token' } as never

function mockHent(html: string, size?: number) {
  const blob = { size: size ?? html.length, text: async () => html } as unknown as Blob
  return vi.fn().mockResolvedValue(blob)
}

let hent: ReturnType<typeof mockHent>

vi.mock('../../lib/api', () => ({
  fetchBlobWithAuth: (...a: unknown[]) => hent(...a),
}))

beforeEach(() => { hent = mockHent('<p>hej</p>') })
afterEach(() => { vi.restoreAllMocks() })

describe('WidgetBlock', () => {
  describe('widget-noncen', () => {
    afterEach(() => {
      delete (window as unknown as Record<string, unknown>).jarvisDesk
    })

    it('saetter noncen paa HVERT script i dokumentet', () => {
      // Maalt 15/10-2026: uden dette koerte intet inline-script i en widget i
      // den pakkede app — prod-CSP'en har ikke `'unsafe-inline'`, og en
      // srcdoc-iframe arver foraelderens policy.
      const dok = '<html><head><script>a()</script></head><body><script>b()</script></body></html>'
      const ud = medNonce(dok, 'N1+/=')
      expect(ud).toContain('<script nonce="N1+/=">a()</script>')
      expect(ud).toContain('<script nonce="N1+/=">b()</script>')
    })

    it('lader dokumentet staa uroert uden nonce', () => {
      // Web, mobil og dev har ingen nonce: dér er `'unsafe-inline'` stadig
      // aktiv, og et nonce-attribut ville vaere et fremmedlegeme.
      const dok = '<script>a()</script>'
      expect(medNonce(dok, '')).toBe(dok)
    })

    it('henter noncen fra broen og bruger den i srcdoc', async () => {
      ;(window as unknown as Record<string, unknown>).jarvisDesk = {
        widgetNonce: async () => 'N1',
      }
      render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
      await waitFor(() => {
        expect(document.querySelector('iframe.rv-widget')).toBeTruthy()
      })
      // Ogsaa hoejde-scriptet skal baere den — det er netop det script der
      // melder hoejden, og det der stod doedt i den pakkede app.
      expect(document.querySelector('iframe.rv-widget')?.getAttribute('srcdoc')).toContain('nonce="N1"')
    })

    it('efterlader srcdoc uden nonce naar broen mangler', async () => {
      render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
      await waitFor(() => {
        expect(document.querySelector('iframe.rv-widget')).toBeTruthy()
      })
      expect(document.querySelector('iframe.rv-widget')?.getAttribute('srcdoc')).not.toContain('nonce=')
    })
  })
  it('sandkassen tillader scripts men ALDRIG same-origin', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html'))
    const sandbox = ramme.getAttribute('sandbox') || ''
    expect(sandbox).toContain('allow-scripts')
    expect(sandbox).not.toContain('allow-same-origin')
    expect(sandbox).not.toContain('allow-top-navigation')
    expect(sandbox).not.toContain('allow-popups')
    expect(sandbox).not.toContain('allow-forms')
  })

  it('dokumentet lægges i srcdoc — iframen får ALDRIG en url', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html'))
    expect(ramme.getAttribute('srcdoc')).toContain('<p>hej</p>')
    expect(ramme.getAttribute('src')).toBeNull()
    // Tokenet må ikke kunne læses af nogen i iframens dokument.
    expect(ramme.getAttribute('srcdoc')).not.toContain('hemmelig-token')
  })

  it('henter fra den DB-backede /media/-sti, ikke sessions-registret', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a-9', filename: 'w.html' }} config={config} />)
    await waitFor(() => expect(hent).toHaveBeenCalled())
    const sti = String(hent.mock.calls[0]?.[1])
    expect(sti).toBe('/attachments/media/a-9')
    // `/attachments/{id}` kender kun denne sessions registry og ville dø ved reload.
    expect(sti).not.toBe('/attachments/a-9')
  })

  it('en widget uden reference siger det frem for at stå tom', async () => {
    render(<WidgetBlock block={{ filename: 'w.html' }} config={config} />)
    expect(await screen.findByText(/uden reference/)).toBeInTheDocument()
  })

  it('et for stort dokument afvises', async () => {
    hent = mockHent('<p>x</p>', 2 * 1024 * 1024)
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    expect(await screen.findByText(/for stor/)).toBeInTheDocument()
  })

  it('en hentefejl vises som tekst, ikke som en tom rude', async () => {
    hent = vi.fn().mockRejectedValue(new Error('403'))
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    expect(await screen.findByText(/kunne ikke vises/)).toBeInTheDocument()
  })

  it('en højde-besked fra et FREMMED vindue ignoreres', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    const foer = ramme.style.height
    // `source` er ikke vores iframe → skal ikke kunne ændre højden.
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'jarvis-widget-hoejde', hoejde: 999 },
      source: window as unknown as MessageEventSource,
    }))
    await new Promise((r) => setTimeout(r, 0))
    expect(ramme.style.height).toBe(foer)
  })

  it('en for tidlig nulmåling må ikke krympe widgetten til 48 px', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    expect(ramme.style.height).toBe('160px')

    // Før layout målte det indlejrede dokument 0 og sendte 0 + sin 24px luft.
    // Accepteres den besked, bliver hele widgetten klippet ved minimum 48px,
    // før en brugbar måling når frem.
    await act(async () => {
      window.dispatchEvent(new MessageEvent('message', {
        data: { type: 'jarvis-widget-hoejde', hoejde: 24 },
        source: ramme.contentWindow as unknown as MessageEventSource,
      }))
    })

    expect(ramme.style.height).toBe('160px')
  })

  it('højde-scriptet følger med dokumentet', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html'))
    expect(ramme.getAttribute('srcdoc')).toContain('jarvis-widget-hoejde')
  })

  it('en højde-besked fra EGEN iframe ændrer højden', async () => {
    // Parret til testen ovenfor. Den viser hvad der ikke må slippe igennem;
    // denne at vejen fra widget'en til rammen virker. Uden den var hele
    // højde-mekanismen utestet — og fejlen 13/10-2026 kunne ikke fanges her:
    // Bjørn kørte 0.6.225 og 0.6.226 og rammen stod fast på 160 px, mens
    // indholdet blev klippet. Kun de to halve tests fandtes.
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    const kilde = ramme.contentWindow as unknown as MessageEventSource
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'jarvis-widget-hoejde', hoejde: 700 },
      source: kilde,
    }))
    await waitFor(() => expect(ramme.style.height).toBe('700px'))
  })

  it('en lang widget vokser forbi 6000 px uden intern scroll', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    const kilde = ramme.contentWindow as unknown as MessageEventSource
    const send = (hoejde: unknown) => window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'jarvis-widget-hoejde', hoejde },
      source: kilde,
    }))

    // 6000 px var Desks gamle loft. En længere tabel blev derfor klippet og
    // Chromium lagde scroll inde i iframen i stedet for i chattråden.
    send(0)
    send(Infinity)
    send(12_000)
    await waitFor(() => expect(ramme.style.height).toBe('12000px'))
  })

  it('et absurd højdetal klemmes stadig af nødværnet', async () => {
    render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />)
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'jarvis-widget-hoejde', hoejde: 999_999 },
      source: ramme.contentWindow as unknown as MessageEventSource,
    }))
    await waitFor(() => expect(ramme.style.height).toBe('100000px'))
  })
})

describe('WidgetBlock sendPrompt-kanalen', () => {
  async function medIframe(onPrompt?: (t: string) => void) {
    render(
      <WidgetPrompt.Provider value={onPrompt ?? null}>
        <WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />
      </WidgetPrompt.Provider>,
    )
    const ramme = await waitFor(() => screen.getByTitle('w.html')) as HTMLIFrameElement
    // `contentWindow` er den eneste afsender vi accepterer.
    const kilde = ramme.contentWindow as unknown as MessageEventSource
    const send = (data: unknown) => window.dispatchEvent(
      new MessageEvent('message', { data, source: kilde }))
    return { send }
  }

  it('en MAERKET besked naar frem med maerket foran', async () => {
    const set: string[] = []
    const { send } = await medIframe((t) => { set.push(t) })
    send({ type: 'jarvis-widget-prompt', tekst: 'sorter efter miss', maerke: '[fra widget «Tabel»]' })
    await waitFor(() => expect(set).toHaveLength(1))
    expect(set[0]).toBe('[fra widget «Tabel»] sorter efter miss')
  })

  it('en UMAERKET besked sendes IKKE', async () => {
    // Staaende regel: umaerket tekst ville laeses som Bjoerns egne ord.
    const set: string[] = []
    const { send } = await medIframe((t) => { set.push(t) })
    send({ type: 'jarvis-widget-prompt', tekst: 'gør noget' })
    send({ type: 'jarvis-widget-prompt', tekst: 'gør noget', maerke: 'Bjørn:' })
    await new Promise((r) => setTimeout(r, 0))
    expect(set).toEqual([])
  })

  it('en besked fra et FREMMED vindue sendes ikke', async () => {
    const set: string[] = []
    render(
      <WidgetPrompt.Provider value={(t) => { set.push(t) }}>
        <WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={config} />
      </WidgetPrompt.Provider>,
    )
    await waitFor(() => screen.getByTitle('w.html'))
    window.dispatchEvent(new MessageEvent('message', {
      data: { type: 'jarvis-widget-prompt', tekst: 'x', maerke: '[fra widget]' },
      source: window as unknown as MessageEventSource,
    }))
    await new Promise((r) => setTimeout(r, 0))
    expect(set).toEqual([])
  })

  it('takten begraenses — en loekke kan ikke spamme samtalen', async () => {
    const set: string[] = []
    const { send } = await medIframe((t) => { set.push(t) })
    for (let i = 0; i < 20; i++) {
      send({ type: 'jarvis-widget-prompt', tekst: `nr ${i}`, maerke: '[fra widget]' })
    }
    await new Promise((r) => setTimeout(r, 0))
    // Foerste slipper igennem; resten falder paa minimums-afstanden.
    expect(set).toHaveLength(1)
  })

  it('tom og overlang tekst afvises', async () => {
    const set: string[] = []
    const { send } = await medIframe((t) => { set.push(t) })
    send({ type: 'jarvis-widget-prompt', tekst: '   ', maerke: '[fra widget]' })
    send({ type: 'jarvis-widget-prompt', tekst: 'x'.repeat(2001), maerke: '[fra widget]' })
    send({ type: 'jarvis-widget-prompt', tekst: 42 as never, maerke: '[fra widget]' })
    await new Promise((r) => setTimeout(r, 0))
    expect(set).toEqual([])
  })

  it('uden onPrompt kastes der ikke — men widget\'en får et ærligt udfald', async () => {
    // (14/11-2026) Testen hed før «sker der ingenting», og det var sandt så
    // længe `WidgetPrompt` var `(tekst) => void`. Nu registrerer fladen at
    // dens handling ikke nåede frem. Navnet skulle følge adfærden — ellers
    // stod der en grøn test tilbage der beskyttede en adfærd vi har forladt.
    const { send } = await medIframe(undefined)
    expect(() => send({ type: 'jarvis-widget-prompt', tekst: 'x', maerke: '[fra widget]' })).not.toThrow()
    expect(await screen.findByRole('note')).toHaveTextContent('kan ikke sende herfra')
  })
})

it('hides the old document immediately when server or attachment changes', async () => {
  const firstConfig = { apiBaseUrl: 'https://one.example/', authToken: 'same-token' } as never
  const secondConfig = { apiBaseUrl: 'https://two.example/', authToken: 'same-token' } as never
  hent = mockHent('<p>private first server</p>')
  const view = render(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={firstConfig} />)
  await waitFor(() => expect(screen.getByTitle('w.html').getAttribute('srcdoc')).toContain('private first server'))
  hent = vi.fn().mockImplementation(() => new Promise(() => {}))
  view.rerender(<WidgetBlock block={{ attachment_id: 'a1', filename: 'w.html' }} config={secondConfig} />)
  expect(screen.queryByTitle('w.html')).toBeNull()
  view.rerender(<WidgetBlock block={{ attachment_id: 'a2', filename: 'w.html' }} config={firstConfig} />)
  expect(screen.queryByTitle('w.html')).toBeNull()
})
