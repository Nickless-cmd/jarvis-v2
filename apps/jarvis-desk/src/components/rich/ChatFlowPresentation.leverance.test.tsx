/**
 * Widgetten maa foerst slippes naar pacen er slut — og pladsen skal vaere
 * reserveret imens, ellers hopper LAYOUTET i stedet for widgetten.
 *
 * Bjørn 29/10-2026: «det bør kun tilføjes naturligt i enden af pacen altså ikk
 * før pacen er slut med en levende forlængning? fade eller sådan noget?»
 *
 * Denne fil styrer `requestAnimationFrame` manuelt, saa pacens ur er
 * deterministisk — samme harness som `ChatFlowPresentation.pacing.test.tsx`.
 */
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// `AttachmentBlock` (som tegner en filblok) kræver SettingsProvider. Uden
// denne mock kastede HELE testen på provideren, og så målte den intet om
// widgettens ankomst — samme fælde som `AttachmentBlock.test.tsx` undgår.
vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))

import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

let rafKo: FrameRequestCallback[] = []
let ur = 0

beforeEach(() => {
  rafKo = []
  ur = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
    rafKo.push(cb)
    return rafKo.length
  })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function frame(ms = 16) {
  ur += ms
  const ko = rafKo
  rafKo = []
  act(() => {
    for (const cb of ko) cb(ur)
  })
}

const LANG = 'Dette er et langt svar som serveren leverede i et enkelt hug, og det maa ikke vises paa én gang, for pacen skal rulle det ud over flere sekunder.'

const widget: ContentBlock = {
  type: 'file',
  filename: 'flade.html',
  mime_type: 'text/html; charset=utf-8',
  kilde: 'generated',
  attachment_id: 'att-widget',
}

const svar: ContentBlock = { type: 'text', text: LANG, phase: 'final_answer' }

function widgetSynlig(container: HTMLElement): boolean {
  const node = container.querySelector('[data-leverance="widget"]')
  if (!node) return false
  return node.getAttribute('data-ankomst') !== 'venter'
}

describe('ChatFlowPresentation — widgetten ankommer efter pacen', () => {
  it('holder widgetten tilbage mens pacen ruller svaret ud', () => {
    const view = render(
      <ChatFlowPresentation blocks={[widget, svar]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-widget"
        paceFinalAnswer />,
    )
    frame()
    frame()
    // Pacen er ikke faerdig: teksten er delvist vist, widgetten er IKKE sluppet.
    const vist = view.container.querySelector('.chat-flow-answer')?.textContent ?? ''
    expect(vist.length).toBeLessThan(LANG.length)
    expect(widgetSynlig(view.container)).toBe(false)
  })

  it('viser ingen tom placeholder mens widgetten venter', () => {
    const view = render(
      <ChatFlowPresentation blocks={[widget, svar]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-widget-plads"
        paceFinalAnswer />,
    )
    frame()
    const plads = view.container.querySelector('[data-leverance-plads]')
    expect(plads).toBeNull()
  })

  it('slipper widgetten naar pacen er faerdig', () => {
    const view = render(
      <ChatFlowPresentation blocks={[widget, svar]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-widget-slip"
        paceFinalAnswer />,
    )
    // Kør uret langt forbi svarets længde.
    for (let i = 0; i < 400; i += 1) frame(50)
    const vist = view.container.querySelector('.chat-flow-answer')?.textContent ?? ''
    expect(vist).toContain(LANG)
    expect(widgetSynlig(view.container)).toBe(true)
  })

  it('en persisteret besked (ingen pace) viser widgetten med det samme', () => {
    const view = render(
      <ChatFlowPresentation blocks={[svar, widget]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-historisk" />,
    )
    expect(widgetSynlig(view.container)).toBe(true)
  })

  it('tegner widgetten ÉT sted — ikke to', () => {
    // Målt 29/10-2026 (Bjørn: «widget bliver vist 2 gange nu? men i bunden af
    // beskeden?»): dengang blev leverancen filtreret ud af svar-lanen og
    // genopstillet i en bundblok, så den stod to steder.
    //
    // 8/12-2026 flyttede leverancen IND i svar-lanen på sin egen plads, så
    // den gamle påstand «nul forekomster i `.chat-flow-answer`» er ikke
    // længere kontrakten. Den invariante der BETYDER noget er den samme:
    // hver forekomst står inde i en leverance-container, og der findes
    // præcis ÉN — ikke en i svaret og en i bunden.
    const view = render(
      <ChatFlowPresentation blocks={[widget, svar]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-widget-dublet"
        paceFinalAnswer />,
    )
    for (let i = 0; i < 400; i += 1) frame(50)
    const antal = (html: string | undefined): number => (html?.match(/flade\.html/g) ?? []).length
    const containere = Array.from(view.container.querySelectorAll('[data-leverance="widget"]'))
    expect(containere).toHaveLength(1)
    const samlet = antal(view.container.innerHTML)
    const iContainere = containere.reduce((n, node) => n + antal(node.innerHTML), 0)
    expect(samlet).toBeGreaterThan(0)
    expect(iContainere).toBe(samlet)
  })

  it('placerer en leverance hvor den blev skabt — ikke i bunden', () => {
    // Komponenten samlede ALLE leverancer i én bundblok via
    // `answer.filter(erLeverance)`, så en fil der blev skabt midt i svaret
    // blev revet ud af sin rækkefølge og lagt under alt andet (GPT, målt
    // 8/12-2026).
    //
    // Målt her på en PDF, ikke en widget: `leveranceIBunden` i
    // `chatFlowModel` flytter bevidst en WIDGET ned under prosaen, fordi
    // `vis_widget` kaldes i en runde før teksten skrives (Bjørns eget krav
    // 27/10-2026: «den ligger stadig i toppen af din besked istedet for
    // bunden»). Den regel er modellens og skal blive. En dokumentfil der
    // derimod skabes MIDT i svaret har sin plads der — og den plads er hvad
    // denne test måler.
    const pdf: ContentBlock = {
      type: 'file',
      filename: 'rapport.pdf',
      mime_type: 'application/pdf',
      kilde: 'generated',
      attachment_id: 'att-pdf',
    }
    const foer: ContentBlock = { type: 'text', text: 'FOER leverancen', phase: 'final_answer' }
    const efter: ContentBlock = { type: 'text', text: 'EFTER leverancen', phase: 'final_answer' }
    const view = render(
      <ChatFlowPresentation blocks={[foer, pdf, efter]} density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-pdf-naturlig" />,
    )
    const html = view.container.querySelector('.chat-flow-answer')?.innerHTML ?? ''
    const iFoer = html.indexOf('FOER leverancen')
    const iLev = html.indexOf('data-leverance="widget"')
    const iEfter = html.indexOf('EFTER leverancen')
    expect(iFoer).toBeGreaterThanOrEqual(0)
    expect(iEfter).toBeGreaterThanOrEqual(0)
    expect(iLev).toBeGreaterThan(iFoer)
    expect(iEfter).toBeGreaterThan(iLev)
  })
})

it('tegner to PNGer på markerede pladser, også ved omvendt udgivelse og genindlæsning', async () => {
  const img = (id: string): ContentBlock => ({ type: 'image', kilde: 'generated', delivery: 'published',
    filename: id + '.png', mime_type: 'image/png', attachment_id: id, tool_use_id: 'tool-' + id,
    src: 'data:image/png;base64,AAA' })
  const text = (value: string): ContentBlock => ({ type: 'text', text: value, phase: 'final_answer', code_answer_start: true })
  const prose = text('Før\n⟦flade:a⟧\nMidt\n⟦flade:b⟧\nEfter')
  const turn = (blocks: ContentBlock[], live = true) => <ChatFlowPresentation blocks={blocks} density="compact"
    streaming={live} status={live ? 'working' : 'done'} finalAnswerStarted runId="mermaid-order" />
  const view = render(turn([prose, img('b')]))
  const order = () => Array.from(view.container.querySelectorAll('p, .generated-gallery'))
    .map(el => el.getAttribute('data-blink-source') ?? el.textContent?.trim())
  for (let i = 0; i < 80; i++) frame()
  expect(order()).toEqual(['Før'])
  view.rerender(turn([prose, img('b'), img('a')]))
  for (const [index, visible] of [['Før', 'a'], ['Før', 'a', 'Midt', 'b']].entries()) {
    for (let i = 0; i < 45; i++) frame()
    expect(order()).toEqual(visible)
    const image = view.container.querySelectorAll('img.generated-main')[index]!
    Object.defineProperty(image, 'complete', { value: true })
    image.dispatchEvent(new Event('load'))
  }
  for (let i = 0; i < 70; i++) frame()
  expect(order()).toEqual(['Før', 'a', 'Midt', 'b', 'Efter'])
  const { foldToolResults } = await import('../../lib/foldToolResults')
  const saved = foldToolResults([text('Før'), img('a'), text('Midt'), img('b'), text('Efter')]
    .map(b => ({ ...b, delivery: 'terminal', src: undefined })))
  view.unmount()
  const restored = render(turn(saved, false))
  expect(Array.from(restored.container.querySelectorAll('p, .generated-gallery'))
    .map(el => el.getAttribute('data-blink-source') ?? el.textContent?.trim())).toEqual(['Før', 'a', 'Midt', 'b', 'Efter'])
})
