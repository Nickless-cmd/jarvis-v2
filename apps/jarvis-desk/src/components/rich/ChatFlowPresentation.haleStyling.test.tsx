import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

// Målt 6/12-2026: halens runder fik det nye DOM (`data-code-round`) men ingen
// styling — næsten hele `raekkevisning.css` er scopet under `.raekkevisning`,
// som kun foldens container bar. Resultatet var rå <button>-kasser uden for
// folden. Et DOM-tjek i jsdom kan ikke se manglende CSS, så testen låser
// SCOPET: hver container der indeholder runder skal bære rod-klassen.
const tool = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'read_file', input: { path: `${id}.txt` }, status: 'done' })
const text = (value: string, start = false): ContentBlock =>
  ({ type: 'text', text: value, code_answer_protocol: 1, code_answer_start: start, phase: start ? 'final_answer' : 'commentary' })
const blocks = [tool('foer'), text('Svar.', true), tool('sen'), text('Syntese.')]

it.each([[true, 'working'], [false, 'done']] as const)('hale-runder bærer .raekkevisning (streaming=%s)', (streaming, status) => {
  const { container } = render(<ChatFlowPresentation mode="living" density="compact" streaming={streaming}
    status={status as 'working'} finalAnswerStarted blocks={blocks} />)
  const haler = [...container.querySelectorAll('.chat-flow-runde-indhold')]
  expect(haler.length).toBeGreaterThan(0)
  for (const hale of haler) {
    expect(hale.querySelector('[data-code-round]')).not.toBeNull()
    expect(hale.classList.contains('raekkevisning')).toBe(true)
  }
})
