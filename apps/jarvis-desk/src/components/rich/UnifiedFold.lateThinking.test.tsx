import { fireEvent, render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import type { ContentBlock } from '../../lib/sseProtocol'
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))
vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: { apiBaseUrl: 'http://test', authToken: 'test' } }) }))
for (const presentation of ['chat', 'code'] as const) {
 it(`${presentation}: keeps the late tool round without private thinking live and after reload`, () => {
  const answer: ContentBlock = { type: 'text', text: 'Slutsvar.', code_answer_start: true, blokId: 'answer' }
  const tool: ContentBlock = { type: 'tool_use', id: 'late-tool', name: 'read_file', input: {path:'package.json'}, status:'done', roundKey:'run:round:3', roundId:'3' }
  const thought: ContentBlock = { type: 'thinking', thinking: 'Kontrollens resultat undersøges.', blokId:'late-thought', roundKey:'run:round:4' }
  const tail: ContentBlock = { type:'text', text:'Den sene tilføjelse.', blokId:'tail', roundKey:'run:round:4', code_answer_protocol:1 }
  const props = { role:'assistant' as const, density:'compact' as const, presentation, runId:`late-thinking-${presentation}` }
  const view = render(<MessageRow {...props} blocks={[answer,tool]} streaming status="working" />)
  const round = view.container.querySelector('[data-code-round]')!
  view.rerender(<MessageRow {...props} blocks={[answer,tool,thought,tail]} streaming status="working" />)
  expect(view.container.querySelectorAll('[data-code-round]')).toHaveLength(1)
  expect(view.container.querySelector('[data-code-round]')).toBe(round)
  fireEvent.click(round.querySelector('button.rv-arbejdsknap')!)
  view.rerender(<MessageRow {...props} blocks={[answer,tool,thought,tail]} streaming={false} status="done" />)
  expect(view.container.querySelector('[data-code-round]')).toBe(round)
  expect(round).toHaveTextContent('package.json')
  expect(view.container).not.toHaveTextContent('Kontrollens resultat undersøges.')
  expect(view.container.querySelector('.chat-flow-answer')).toHaveTextContent('Den sene tilføjelse.')
  view.unmount()
  const saved = render(<MessageRow {...props} blocks={[answer,tool,thought,tail]} streaming={false} status="done" />)
  fireEvent.click(saved.container.querySelector('button.rv-tur')!)
  expect(saved.container.querySelectorAll('[data-code-round]')).toHaveLength(1)
  fireEvent.click(saved.container.querySelector('button.rv-arbejdsknap')!)
  expect(saved.container.querySelector('[data-code-round]')).toHaveTextContent('package.json')
  expect(saved.container).not.toHaveTextContent('Kontrollens resultat undersøges.')
 })
}
