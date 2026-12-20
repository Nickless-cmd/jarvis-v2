import { fireEvent, render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

const tool = (n: number): ContentBlock => ({ type: 'tool_use', id: `tool-${n}`, name: 'bash',
  input: {}, status: 'done', result: 'ok', roundKey: `run:round:${n}`, roundComplete: true })
const answer: ContentBlock = { type: 'text', text: 'Første svar.', phase: 'final_answer',
  delivery: 'terminal', code_answer_protocol: 1, blokId: 'answer' }
const synthesis: ContentBlock = { type: 'text', text: 'Nu undersøger jeg næste del.',
  phase: 'commentary', code_answer_protocol: 1, blokId: 'synthesis', roundKey: 'run:round:2' }

for (const presentation of ['chat', 'code'] as const) describe(`${presentation}: sammenhængende sent arbejde`, () => {
  const view = (blocks: ContentBlock[], streaming = true) => <MessageRow presentation={presentation}
    role="assistant" density="compact" blocks={blocks} streaming={streaming}
    status={streaming ? 'working' : 'done'} finalAnswerStarted runId="run" turId="turn" />

  it('bevarer én rundelinje og dens åbne tilstand, når tekstløse runder tilføjes', () => {
    const { container, rerender } = render(view([answer, tool(1)]))
    const first = container.querySelector('.rv-arbejdsknap') as HTMLElement
    expect(first).not.toBeNull()
    fireEvent.click(first)
    expect(first).toHaveAttribute('aria-expanded', 'true')
    rerender(view([answer, tool(1), tool(2), tool(3)]))
    expect(container.querySelectorAll('.rv-arbejdsknap')).toHaveLength(1)
    expect(container.querySelector('.rv-arbejdsknap')).toBe(first)
    expect(first).toHaveAttribute('aria-expanded', 'true')
    expect(container.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]')).toHaveLength(1)
    rerender(view([answer, tool(1), tool(2), tool(3)], false))
    expect(container.querySelectorAll('.rv-arbejdsknap')).toHaveLength(1)
    expect(container.querySelector('.rv-arbejdsknap')).toBe(first)
  })

  it('en synlig syntese deler arbejdet; de efterfølgende tekstløse runder samles', () => {
    const { container } = render(view([answer, tool(1), synthesis, tool(2), tool(3)]))
    expect(container.querySelectorAll('.rv-arbejdsknap')).toHaveLength(2)
    expect(container).toHaveTextContent('Nu undersøger jeg næste del.')
  })

  it('samler også tekstløse runder ved indlæsning af historik', () => {
    const blocks = [answer, tool(1), tool(2), tool(3)]
    const { container } = render(view(JSON.parse(JSON.stringify(blocks)), false))
    expect(container.querySelectorAll('.rv-arbejdsknap')).toHaveLength(1)
  })
})
