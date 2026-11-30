import { render } from '@testing-library/react'
import { beforeEach, expect, it } from 'vitest'
import { CodeMessageRows, type LiveCodeRow } from './CodeMessageRows'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { RAEKKE_KEY } from '../../lib/visningsPref'
import type { LocalMessage } from '../../contexts/SessionContext'
import type { ContentBlock } from '../../lib/sseProtocol'

beforeEach(() => localStorage.setItem(RAEKKE_KEY, '1'))
const blocks: ContentBlock[] = [{ type: 'text', text: 'An answer that keeps its node.', phase: 'final_answer', code_answer_start: true }]
const live: LiveCodeRow = { id: 'handoff', props: { presentation: 'code', role: 'assistant', blocks,
  density: 'compact', streaming: false, runId: 'handoff', turId: 'logical-turn', finalAnswerStarted: true } }
const saved: LocalMessage = { id: 'message-from-server', role: 'assistant', content: blocks,
  run_id: 'handoff', created_at: '2026-11-30T12:00:00Z' }
const savedProps = (m: LocalMessage) => ({ ...live.props, turId: undefined, blocks: m.content, beskedId: m.id })
const draw = (messages: LocalMessage[], row?: LiveCodeRow) => <SettingsProvider>
  <CodeMessageRows messages={messages} live={row} savedProps={savedProps} />
</SettingsProvider>

it('retains the answer and markdown nodes when the saved server row replaces the live row', () => {
  const { container, rerender } = render(draw([], live))
  const answer = container.querySelector('.rv-svar')
  const paragraph = container.querySelector('.rv-svar p')
  expect(paragraph).not.toBeNull()
  rerender(draw([saved]))
  expect(container.querySelector('.rv-svar')).toBe(answer)
  expect(container.querySelector('.rv-svar p')).toBe(paragraph)
  expect(container.querySelector('[data-rail-id]')).toHaveAttribute('data-rail-id', saved.id)
})

it('keeps live ownership when a saved copy arrives before pacing hands it over', () => {
  const { container } = render(draw([saved], { ...live, props: { ...live.props,
    blocks: [{ type: 'text', text: 'Visible prefix.', phase: 'final_answer' }] } }))
  expect(container.querySelectorAll('.msg-jarvis-wrap')).toHaveLength(1)
  expect(container).toHaveTextContent('Visible prefix.')
  expect(container).not.toHaveTextContent('An answer that keeps its node.')
})
