import { expect, it } from 'vitest'
import { answerRoundTimeline } from './answerRoundTimeline'
import type { ContentBlock } from './sseProtocol'

it('keeps partial answers and parallel tool rounds in source order', () => {
  const blocks: ContentBlock[] = [
    { type: 'text', text: 'A', phase: 'final_answer' },
    { type: 'tool_use', id: 'a', name: 'bash', input: {} },
    { type: 'tool_use', id: 'b', name: 'bash', input: {} },
    { type: 'text', text: 'Synthesis', phase: 'commentary' },
    { type: 'text', text: 'B', phase: 'final_answer' },
  ]
  const timeline = answerRoundTimeline(blocks)
  expect(timeline.map((item) => item.kind)).toEqual(['content', 'round', 'content', 'content'])
  expect(timeline[1]).toMatchObject({ key: 'round:a', blocks: blocks.slice(1, 3) })
  expect(answerRoundTimeline([...blocks, { type: 'text', text: 'C' }])[1]?.key).toBe('round:a')
})

it('splits consecutive runtime rounds without requiring synthesis to arrive', () => {
  const timeline = answerRoundTimeline([
    { type: 'tool_use', id: 'a', roundId: 'a', roundComplete: true, name: 'bash', input: {} },
    { type: 'tool_use', id: 'b', roundId: 'a', roundComplete: true, name: 'bash', input: {} },
    { type: 'tool_use', id: 'c', name: 'bash', input: {} },
  ])
  expect(timeline.map((item) => item.key)).toEqual(['round:a', 'round:c'])
})
