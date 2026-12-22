/**
 * Et svar uden modellens markør kendes først ved `done` (målt 22/12-2026 i desk: +66 px på ét billede,
 * teksten tegnet to gange). Svaret skal da åbne sig i takt med folden — men kun når det KOMMER mens rækken er
 * monteret, og kun når det er højere end et enkelt første ord.
 */
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))

import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

const vaerktoej = { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done', roundKey: 'r1', roundComplete: true } as unknown as ContentBlock
const arbejde: ContentBlock = { type: 'text', text: 'Jeg har slået det op og samlet resultatet i to sætninger.', phase: 'commentary' }
const svar = { type: 'text', text: 'Jeg har slået det op og samlet resultatet i to sætninger.', phase: 'final_answer', delivery: 'terminal' } as unknown as ContentBlock

function hoejde(px: number) {
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(px)
}
const svarEl = (c: HTMLElement) => c.querySelector('.chat-flow-answer')

// `rAF` styres manuelt: pacen afslører svaret frame for frame, og først når teksten er synlig er svaret «begyndt».
let rafKo: FrameRequestCallback[] = []
let ur = 0
beforeEach(() => {
  rafKo = []
  ur = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => { rafKo.push(cb); return rafKo.length })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })
function frames(n = 60) {
  for (let i = 0; i < n; i++) {
    ur += 16
    const ko = rafKo
    rafKo = []
    act(() => { for (const cb of ko) cb(ur) })
  }
}

describe('ChatFlowPresentation — sent svar glider ind', () => {
  it('mærker svaret når det kommer efter arbejdet og er højere end 48 px', () => {
    hoejde(120)
    const v = render(<ChatFlowPresentation blocks={[vaerktoej, arbejde]} density="compact" streaming status="working" finalAnswerStarted={false} runId="run-sent-1" />)
    expect(svarEl(v.container)).toBeNull()
    v.rerender(<ChatFlowPresentation blocks={[vaerktoej, svar]} density="compact" streaming={false} status="done" finalAnswerStarted runId="run-sent-1" />)
    frames()
    const el = svarEl(v.container) as HTMLElement
    expect(el).not.toBeNull()
    expect(el.hasAttribute('data-ankommer')).toBe(true)
    expect(el.style.getPropertyValue('--svar-hoejde')).toBe('120px')
  })

  it('rører ikke et svar der begynder med sit første ord (lav højde)', () => {
    hoejde(22)
    const v = render(<ChatFlowPresentation blocks={[vaerktoej, arbejde]} density="compact" streaming status="working" finalAnswerStarted={false} runId="run-sent-2" />)
    v.rerender(<ChatFlowPresentation blocks={[vaerktoej, svar]} density="compact" streaming={false} status="done" finalAnswerStarted runId="run-sent-2" />)
    frames()
    expect(svarEl(v.container)?.hasAttribute('data-ankommer')).toBe(false)
  })

  it('rører ikke en indlæst historik der allerede har svaret ved mount', () => {
    hoejde(120)
    const v = render(<ChatFlowPresentation blocks={[vaerktoej, svar]} density="compact" streaming={false} status="done" finalAnswerStarted={false} runId="run-sent-3" />)
    expect(svarEl(v.container)?.hasAttribute('data-ankommer')).toBe(false)
  })

  it('fjerner mærket når animationen er slut', () => {
    hoejde(120)
    const v = render(<ChatFlowPresentation blocks={[vaerktoej, arbejde]} density="compact" streaming status="working" finalAnswerStarted={false} runId="run-sent-4" />)
    v.rerender(<ChatFlowPresentation blocks={[vaerktoej, svar]} density="compact" streaming={false} status="done" finalAnswerStarted runId="run-sent-4" />)
    frames()
    const el = svarEl(v.container) as HTMLElement
    el.dispatchEvent(new Event('animationend'))
    expect(el.hasAttribute('data-ankommer')).toBe(false)
    expect(el.style.getPropertyValue('--svar-hoejde')).toBe('')
  })
})
