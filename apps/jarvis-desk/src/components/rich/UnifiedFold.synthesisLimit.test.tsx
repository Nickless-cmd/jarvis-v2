import { fireEvent, render } from '@testing-library/react'
import { it, expect, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { SettingsProvider } from '../../contexts/SettingsContext'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { PropsWithChildren } from 'react'
const wrapper = ({ children }: PropsWithChildren) => <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 't' }}>{children}</SettingsProvider>
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))
const work: ContentBlock = { type: 'tool_use', id: 'tool', name: 'read_file', input: {}, status: 'done', roundKey: 'r1' }
const long = 'Æ'.repeat(349) + '😀' + ' HELE RESTEN BEVARES.'
for (const presentation of ['chat', 'code'] as const) {
  it(`${presentation}: limits work only and reveals exact full synthesis through the existing head`, () => {
    const synthesis: ContentBlock = { type: 'text', text: long, blokId: 'synthesis', phase: 'commentary', code_answer_protocol: 1 }
    const props = { role: 'assistant' as const, density: 'compact' as const, presentation, turId: `limit-${presentation}`, runId: `limit-${presentation}` }
    const { container, rerender, unmount } = render(<MessageRow {...props} blocks={[work, synthesis]} streaming status="working" />, { wrapper })
    const preview = container.querySelector('.rv-mellem')!
    expect(preview.textContent).toBe(Array.from(long).slice(0, 350).join(''))
    expect(synthesis.text).toBe(long)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    const answer: ContentBlock = { type: 'text', text: 'Svar ' + long, blokId: 'answer', delivery: 'terminal', code_answer_protocol: 1 }
    // Deliberately omit the system fold signal and code_answer_start.
    rerender(<MessageRow {...props} blocks={[work, synthesis, answer]} streaming status="working" />)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
    expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Svar ' + long)
    fireEvent.click(container.querySelector('button.rv-tur')!)
    expect(container.querySelector('.rv-mellem')!.textContent).toBe(long)
    const late: ContentBlock = { ...work, id: 'late', roundKey: 'r2' }
    rerender(<MessageRow {...props} blocks={[work, synthesis, answer, late]} streaming status="reconnecting" />)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    expect(container.querySelector('.rv-mellem')!.textContent).toBe(long)
    unmount()
    // Reload has the saved authoritative stamp, not the ephemeral system signal.
    const saved = render(<MessageRow role="assistant" density="compact" presentation={presentation}
      runId={`reload-${presentation}`} blocks={[work, synthesis, answer, late]} streaming={false} status="done" />, { wrapper })
    expect(saved.container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
    fireEvent.click(saved.container.querySelector('button.rv-tur')!)
    expect(saved.container.querySelector('.rv-mellem')!.textContent).toBe(long)
    expect(saved.container.querySelector('.chat-flow-answer')).toHaveTextContent('Svar ' + long)
  })
  it(`${presentation}: short synthesis remains unchanged; long uncertain work never folds itself`, () => {
    const props = { role: 'assistant' as const, density: 'compact' as const, presentation, turId: `short-${presentation}` }
    const synthesis: ContentBlock = { type: 'text', text: 'Jeg tjekker næste led.', phase: 'commentary', code_answer_protocol: 1 }
    const { container, rerender } = render(<MessageRow {...props} blocks={[work, synthesis]} streaming status="working" />, { wrapper })
    expect(container.querySelector('.rv-mellem')!.textContent).toBe('Jeg tjekker næste led.')
    rerender(<MessageRow {...props} blocks={[work, { ...synthesis, text: long }]} streaming status="working" />)
    expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    expect(container.querySelector('.chat-flow-answer')).toBeNull()
  })
}
it.each(['chat', 'code'] as const)('%s: completed work without tools remains accessible through the same head', presentation => {
 const synthesis: ContentBlock = { type: 'text', text: long, blokId: 'without-tool', phase: 'commentary', code_answer_protocol: 1 }
 const answer: ContentBlock = { type: 'text', text: 'Slutsvar.', blokId: 'without-tool-answer', code_answer_start: true }
 const { container } = render(<MessageRow role="assistant" density="compact" presentation={presentation}
   runId={`no-tool-${presentation}`} blocks={[synthesis, answer]} streaming={false} status="done" />, { wrapper })
 const head = container.querySelector('button.rv-tur')
 expect(head).not.toBeNull()
 fireEvent.click(head!)
 expect(container.querySelector('.rv-mellem')!.textContent).toBe(long)
 expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Slutsvar.')
})
it.each(['chat', 'code'] as const)('%s: final Intelligent UI and long answer text bypass the synthesis preview', presentation => {
 const prose = 'Uændret svartekst. '.repeat(30)
 const answer: ContentBlock = { type: 'text', text: prose + '\n```jarvis-ui\n' + JSON.stringify({ type: 'callout', title: 'Svarpræsentation', body: 'Hele præsentationen.', tone: 'info' }) + '\n```', code_answer_start: true, blokId: 'iui-answer' }
 const { container } = render(<MessageRow role="assistant" density="compact" presentation={presentation}
   runId={`iui-${presentation}`} blocks={[work, answer]} streaming={false} status="done" />, { wrapper })
 expect(container.querySelector('.chat-flow-answer')).toHaveTextContent(prose.trim())
 expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Hele præsentationen.')
 expect(answer.text).toContain(prose)
})
