import { expect, it } from 'vitest'
import { terminalContentVisible } from './terminalDelivery'

it('waits for paced terminal content even when a partial answer is visible', () => {
  const blocks = [{ type: 'text' as const, text: 'Partial', phase: 'final_answer' as const },
    { type: 'text' as const, text: '', delivery: 'terminal' as const }]
  expect(terminalContentVisible(blocks, true)).toBe(false)
  expect(terminalContentVisible([...blocks, { type: 'text', text: 'F', delivery: 'terminal' }], true)).toBe(true)
  expect(terminalContentVisible(blocks, false)).toBe(false)
})
