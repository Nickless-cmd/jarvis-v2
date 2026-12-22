/** Den ventende aktive linje skal også stå i den rigtige visning (chat/code deler ChatFlowPresentation). */
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))

import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

const syntese: ContentBlock = { type: 'text', text: 'Jeg slår op hvor mange samtaler du har.', phase: 'commentary' }
const kald = { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done', roundKey: 'r1', roundComplete: true } as unknown as ContentBlock

let rafKo: FrameRequestCallback[] = []
let ur = 0
beforeEach(() => {
  vi.useFakeTimers()
  rafKo = []; ur = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => { rafKo.push(cb); return rafKo.length })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
function tid() {
  for (let i = 0; i < 600; i++) { ur += 16; const ko = rafKo; rafKo = []; act(() => { for (const cb of ko) cb(ur); vi.advanceTimersByTime(16) }) }
}
const aktive = (c: HTMLElement) => c.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]').length
/** Turens første linje (før nogen runde findes) ejes af chat-flowets egen levende linje. */
const levende = (c: HTMLElement) => c.querySelectorAll('.chat-flow-activity--living').length

describe('ChatFlowPresentation — ventende aktiv linje', () => {
  it('syntese efter en runde: den ventende rundelinje står når syntesen har stået stille', () => {
    const v = render(<ChatFlowPresentation blocks={[kald, syntese]} density="compact" streaming status="working" finalAnswerStarted={false} runId="run-vent" />)
    tid()
    expect(aktive(v.container)).toBe(1)
  })

  it('syntese som det første i turen: der står en aktiv linje (chat-flowets egen)', () => {
    const v = render(<ChatFlowPresentation blocks={[syntese]} density="compact" streaming status="working" finalAnswerStarted={false} runId="run-vent-foerst" />)
    tid()
    expect(aktive(v.container) + levende(v.container)).toBeGreaterThanOrEqual(1)
  })

  it('ingen ventende linje når turen ikke kører', () => {
    const v = render(<ChatFlowPresentation blocks={[kald, syntese]} density="compact" streaming={false} status="done" finalAnswerStarted={false} runId="run-vent-slut" />)
    tid()
    expect(aktive(v.container)).toBe(0)
  })
})
