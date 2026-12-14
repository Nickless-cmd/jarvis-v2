/**
 * Foldens livscyklus (`afmonterede`, `kollapsRefs`) følger `segment.nøgle` —
 * samme identitet som React-key — ikke kilde-id'et.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render } from '@testing-library/react'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

const tekst = (text: string, over: Record<string, unknown>): ContentBlock =>
  ({ type: 'text', text, ...over }) as ContentBlock

const svar = tekst('Svaret.', { phase: 'final_answer', code_answer_start: true, blokId: 'b1' })
const hale = tekst('sen runde', { phase: 'commentary', roundKey: 'run:round:1' })
const kald = { type: 'tool_use', id: 'k1', name: 'bash', input: {}, status: 'done', roundKey: 'run:round:1' } as ContentBlock
const tidligere = tekst('tidligere runde', { phase: 'commentary', roundKey: 'run:round:0' })

const visning = (blocks: ContentBlock[]) => (
  <ChatFlowPresentation
    mode="living" density="compact" workingStep={null} rundeEtiketter={{}} tankeResumeer={{}}
    tokens={0} config={{} as never} blocks={blocks} streaming={false} status="done" finalAnswerStarted
  />
)

afterEach(() => { vi.useRealTimers() })

describe('foldens livscyklus overlever et skift i kilde-id', () => {
  it('en lukket hale-runde beholder sin identitet ved indsættelse før svaret', () => {
    vi.useFakeTimers()
    const view = render(visning([svar, hale, kald]))
    const runde = () => view.container.querySelector('.chat-flow-runde[data-gruppe="run:round:1"]')
    const original = runde()
    expect(original).toHaveAttribute('data-levetid', 'kollapset')
    act(() => { vi.advanceTimersByTime(1300) })
    expect(runde()).toBe(original)
    expect(runde()).toHaveAttribute('data-levetid', 'kollapset')

    // En tidligere runde indsættes: halens kilde-id går fra text:0 til text:1.
    view.rerender(visning([tidligere, svar, hale, kald]))
    expect(runde()).toBe(original)
    expect(runde()).toHaveAttribute('data-levetid', 'kollapset')
  })
})
