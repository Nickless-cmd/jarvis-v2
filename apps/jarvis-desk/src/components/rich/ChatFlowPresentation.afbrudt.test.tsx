/**
 * En præsentation er en DEL AF SLUTSVARET — ikke et spor af arbejdet.
 *
 * To ting blev målt forkerte 8/12-2026 (GPT, efterprøvet mod koden):
 *
 * 1. Gaten dækkede kun `text/html`, så et genereret billede eller en video
 *    blev tegnet midt i arbejdsrunden. Samme slags leverance, anden medietype.
 * 2. Frigivelsen var `status !== 'working'`. `interrupted` og `error` er OGSÅ
 *    «ikke working», så en afbrudt tur frigav præsentationen automatisk —
 *    som om den var afleveret. En død tur leverer ikke.
 *
 * Denne fil laaser begge: typen maa ikke afgoere om gaten gaelder, og en doed
 * tur maa ikke maerkes som ankommet.
 */
import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))

import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

const svar: ContentBlock = { type: 'text', text: 'Et svar.', phase: 'final_answer' }

const htmlWidget: ContentBlock = {
  type: 'file',
  filename: 'flade.html',
  mime_type: 'text/html; charset=utf-8',
  kilde: 'generated',
  attachment_id: 'att-html',
}

// Samme slags leverance, anden medietype. Gaten skal ikke kunne se forskel.
const genereretBillede: ContentBlock = {
  type: 'image',
  src: 'data:image/png;base64,AA',
  kilde: 'generated',
  attachment_id: 'att-img',
}

const genereretVideo: ContentBlock = {
  type: 'video',
  src: 'data:video/mp4;base64,AA',
  kilde: 'generated',
  attachment_id: 'att-vid',
}

const ankomst = (container: HTMLElement): string | null =>
  container.querySelector('[data-leverance="widget"]')?.getAttribute('data-ankomst') ?? null

describe('ChatFlowPresentation — præsentationen er en del af slutsvaret', () => {
  it.each([
    ['html-widget', htmlWidget],
    ['genereret billede', genereretBillede],
    ['genereret video', genereretVideo],
  ])('%s holdes tilbage mens turen arbejder', (_navn, blok) => {
    const view = render(
      <ChatFlowPresentation blocks={[blok, svar]} mode="living" density="compact"
        streaming status="working" finalAnswerStarted={false} runId={`run-${_navn}`} />,
    )
    // Intet ankommet medlem af leverance-containeren: gaten gaelder typen.
    expect(ankomst(view.container)).not.toBe('ankommet')
  })

  it('en afbrudt tur maerkes afbrudt — den frigives ikke som afleveret', () => {
    const view = render(
      <ChatFlowPresentation blocks={[htmlWidget, svar]} mode="living" density="compact"
        streaming={false} status="interrupted" finalAnswerStarted={false} runId="run-afbrudt" />,
    )
    // Fladen maa gerne vaere SYNLIG — output skal ikke forsvinde — men den er
    // ikke en leverance: maerkningen siger at turen døde.
    expect(ankomst(view.container)).toBe('afbrudt')
  })

  it('en fejlet tur maerkes afbrudt', () => {
    const view = render(
      <ChatFlowPresentation blocks={[htmlWidget, svar]} mode="living" density="compact"
        streaming={false} status="error" finalAnswerStarted={false} runId="run-fejl" />,
    )
    expect(ankomst(view.container)).toBe('afbrudt')
  })

  it.each(['hung', 'reconnecting'] as const)(
    'en %s transporttilstand frigiver ikke en uafleveret præsentation', (status) => {
      const view = render(
        <ChatFlowPresentation blocks={[htmlWidget, svar]} mode="living" density="compact"
          streaming={false} status={status} finalAnswerStarted={false} runId={`run-${status}`} />,
      )
      expect(view.container.querySelector('[data-leverance="widget"]')).toBeNull()
    },
  )

  it('en afleveret tur maerkes ankommet', () => {
    const view = render(
      <ChatFlowPresentation blocks={[htmlWidget, svar]} mode="living" density="compact"
        streaming={false} status="done" finalAnswerStarted runId="run-afleveret" />,
    )
    expect(ankomst(view.container)).toBe('ankommet')
  })
})
