import { describe, expect, it } from 'vitest'
import type { ContentBlock } from './sseProtocol'
import { answerBoundaryIndex } from './codeTurnPresentation'
import { projectRounds } from './roundPresentation'
import { deriveChatFlow } from './chatFlowModel'
import { opdel } from './raekkeModel'
import { messageToBlocks } from './normalizeMessage'

// Projektionen er den eneste kilde: «svaret er begyndt» og «sent arbejde» læses af `projectRounds`.
const codeAnswerStarted = (blocks: readonly ContentBlock[]) => projectRounds({ blocks, phase: 'working' }).answerStarted
const codeHasLateWork = (blocks: readonly ContentBlock[]) =>
  projectRounds({ blocks, phase: 'working' }).nodes.some(n => n.kind === 'round' && n.slot === 'late')


// Sanitized production shape: opening marked final_answer, 12 work rounds,
// an uncommitted completion, and then the actual terminal delivery.
const work: ContentBlock[] = Array.from({ length: 12 }, (_, i) => [
  { type: 'text', text: `Synthesis ${i}`, phase: i === 0 ? 'final_answer' : 'commentary', roundKey: `run:round:${i}` },
  { type: 'tool_use', id: `tool-${i}`, name: 'read_file', input: {}, roundKey: `run:round:${i}` },
] as ContentBlock[]).flat()
const candidate: ContentBlock = { type: 'text', text: 'Uncommitted completion', phase: 'final_answer', roundKey: 'run:round:12' }
const terminal: ContentBlock = { type: 'text', text: 'Delivered answer', phase: 'final_answer', delivery: 'terminal', roundKey: 'run:round:12' }

describe('production legacy synthesis must stay before the fold', () => {
  it('does not open the answer lane at any live prefix before delivery', () => {
    const source = [...work, candidate]
    for (let n = 1; n <= source.length; n++) {
      const blocks = source.slice(0, n)
      expect(answerBoundaryIndex(blocks)).toBe(-1)
      expect(codeAnswerStarted(blocks)).toBe(false)
      expect(projectRounds({ blocks, phase: 'working' }).answerStarted).toBe(false)
      expect(opdel(blocks, true, false, true).svar).toEqual([])
      expect(deriveChatFlow({ blocks, finalAnswerStarted: false, status: 'working' }).finalBlocks).toEqual([])
    }
  })
  it.each(['working', 'done'] as const)('folds pre-delivery synthesis in both models (%s)', status => {
    const blocks = [...work, candidate, terminal]
    expect(answerBoundaryIndex(blocks)).toBe(25)
    expect(codeHasLateWork(blocks)).toBe(false)
    expect(opdel(blocks, status === 'working', true, true).svar).toEqual([terminal])
    const model = deriveChatFlow({ blocks, finalAnswerStarted: true, status })
    expect(model.finalBlocks).toEqual([terminal])
    expect(model.segmenter.filter(s => s.plassering === 'foer').flatMap(s => s.blokke)).toEqual([...work, candidate])
  })
  it('preserves explicit partial answers and later work in place', () => {
    const answer: ContentBlock = { type: 'text', text: 'Partial answer', code_answer_start: true, code_answer_protocol: 1, roundKey: 'run:round:12' }
    const late: ContentBlock = { type: 'tool_use', name: 'read_file', id: 'late', input: {}, roundKey: 'run:round:13' }
    const blocks = [...work, answer, late, terminal]
    expect(answerBoundaryIndex(blocks)).toBe(work.length)
    expect(codeHasLateWork(blocks)).toBe(true)
    expect(opdel(blocks, false, true, true).svar).toEqual([answer, late, terminal])
    expect(deriveChatFlow({ blocks, finalAnswerStarted: true, status: 'done' }).finalBlocks).toEqual([answer, terminal])
  })
})

// Exercise the real history decoder, not only already-normalized render blocks.
it('preserves the terminal boundary through persisted history decoding', () => {
  const persisted = [...work, candidate, terminal].map(b => ({ ...b, round_key: 'roundKey' in b ? b.roundKey : undefined }))
  const decoded = messageToBlocks({ content: '', content_json: persisted })
  expect(decoded.at(-1)).toMatchObject({ delivery: 'terminal', roundKey: 'run:round:12' })
  expect(opdel(decoded, false, false, true, true).svar).toEqual([terminal])
  expect(deriveChatFlow({ blocks: decoded, finalAnswerStarted: false, status: 'done' }).finalBlocks).toEqual([terminal])
})

describe('finished turn without answer stamps (message 391973 shape)', () => {
  const blocks: ContentBlock[] = [
    ...work,
    { type: 'text', text: 'Closing prose', phase: 'commentary', roundKey: 'run:round:12' } as ContentBlock,
  ]
  it('code mode: closing prose is the answer when finished, work while live', () => {
    const closing = blocks[blocks.length - 1]
    expect(opdel(blocks, false, false, true, true).svar).toEqual([closing])
    expect(opdel(blocks, true, false, true, false).svar).toEqual([])
  })
  it('chat mode: closing prose becomes finalBlocks only when done', () => {
    const closing = blocks[blocks.length - 1]
    expect(deriveChatFlow({ blocks, finalAnswerStarted: false, status: 'done' }).finalBlocks).toEqual([closing])
    expect(deriveChatFlow({ blocks, finalAnswerStarted: false, status: 'working' }).finalBlocks).toEqual([])
  })
})
