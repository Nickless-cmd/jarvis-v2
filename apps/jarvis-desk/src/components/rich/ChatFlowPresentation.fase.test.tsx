/**
 * FASEN — ikke pacen — afgør hvornår en flade må tegnes (Bjørn 8/12-2026).
 *
 * Kontrakten: «Flader, widgets, diagrammer … skal først tegnes i slutsvaret.
 * Arbejdsrunderne viser arbejdet. Slutsvaret viser leverancen.» Og den skal
 * håndhæves af runtime-fasen, ikke af et klient-gæt om hvorvidt jeg er færdig.
 *
 * Den gamle gate var `paceFinalAnswer && !svarFaerdigPacet`. `paceFinalAnswer`
 * er kun sat i de flows der pacer svaret — uden den var gaten falsk fra første
 * frame, og en leverance der ankom MIDT i arbejdsrunden blev tegnet med det
 * samme. Denne fil beviser at `finalAnswerStarted` nu er den bindende port.
 *
 * Samme harness som `ChatFlowPresentation.leverance.test.tsx`: `rAF` styres
 * manuelt, så pacens ur er deterministisk.
 */
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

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

const LANG =
  'Dette er et langt svar som serveren leverede i et enkelt hug, og det maa ikke vises paa en gang, for pacen skal rulle det ud over flere sekunder.'

const widget: ContentBlock = {
  type: 'file',
  filename: 'flade.html',
  mime_type: 'text/html; charset=utf-8',
  kilde: 'generated',
  attachment_id: 'att-widget',
}

const arbejde: ContentBlock = { type: 'text', text: LANG, phase: 'commentary' }
const svar: ContentBlock = { type: 'text', text: LANG, phase: 'final_answer' }

/** Er leverance-containeren monteret med indhold — ikke bare til stede som plads? */
function leveranceSynlig(container: HTMLElement): boolean {
  return container.querySelector('[data-leverance="widget"]') !== null
}

describe('ChatFlowPresentation — fladen venter på runtime-fasen', () => {
  it('tegner IKKE fladen mens arbejdet kører, selv uden pace-flag', () => {
    // Det er den gamle fejl: `paceFinalAnswer` var ikke sat, så gaten var
    // falsk og widgetten blev tegnet midt i arbejdsrunden.
    const view = render(
      <ChatFlowPresentation blocks={[arbejde, widget]} mode="living" density="compact"
        streaming status="working" finalAnswerStarted={false} runId="run-fase-arbejde" />,
    )
    frame()
    expect(leveranceSynlig(view.container)).toBe(false)
  })

  it('tegner IKKE fladen mens teksten strømmer ind som slutsvar — kun når fasen er erklæret', () => {
    const view = render(
      <ChatFlowPresentation blocks={[svar, widget]} mode="living" density="compact"
        streaming status="working" finalAnswerStarted={false} runId="run-fase-svar-uden-signal" />,
    )
    frame()
    expect(leveranceSynlig(view.container)).toBe(false)
  })

  it('tegner fladen når runtime HAR erklæret slutsvaret', () => {
    const view = render(
      <ChatFlowPresentation blocks={[svar, widget]} mode="living" density="compact"
        streaming={false} status="working" finalAnswerStarted runId="run-fase-erklæret" />,
    )
    expect(leveranceSynlig(view.container)).toBe(true)
  })

  it('tegner fladen i en persisteret, terminal tur uden fase-signal', () => {
    // Historikken har ingen `final_answer_start` — men turen er slut, og en
    // gemt besked må aldrig skjule sin egen leverance.
    const view = render(
      <ChatFlowPresentation blocks={[svar, widget]} mode="living" density="compact"
        streaming={false} status="done" finalAnswerStarted={false} runId="run-fase-historik" />,
    )
    expect(leveranceSynlig(view.container)).toBe(true)
  })

  it('holder fladen i arbejdsloggen — den må ikke dukke op i svar-lanen', () => {
    const view = render(
      <ChatFlowPresentation blocks={[arbejde, widget]} mode="living" density="compact"
        streaming status="working" finalAnswerStarted={false} runId="run-fase-lane" />,
    )
    frame()
    const html = view.container.querySelector('.chat-flow-answer')?.innerHTML
    expect((html?.match(/flade\.html/g) ?? []).length).toBe(0)
  })
})
