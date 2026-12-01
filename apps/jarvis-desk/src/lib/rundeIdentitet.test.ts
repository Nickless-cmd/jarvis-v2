import { describe, it, expect } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import { foldToolResults } from './foldToolResults'
import type { StreamEvent } from './sseProtocol'

const start = (index: number, content_block: Record<string, unknown>): StreamEvent =>
  ({ type: 'content_block_start', index, content_block } as StreamEvent)
const R0 = 'run:round:0'
const R1 = 'run:round:1'

describe('autoritativ rundeidentitet (roundKey)', () => {
  it('stemples ved fødslen på tænkning, tekst og kald', () => {
    const s = [
      start(0, { type: 'thinking', thinking: '', round_key: R0 }),
      start(1, { type: 'text', text: '', phase: 'commentary', round_key: R0 }),
      start(2, { type: 'tool_use', id: 'c0', name: 'bash', input: {}, round_key: R0 }),
      start(3, { type: 'thinking', thinking: '', round_key: R1 }),
    ].reduce(streamReducer, initialStreamState())
    expect(s.blocks.map((b) => (b && 'roundKey' in b ? b.roundKey : undefined))).toEqual([R0, R0, R0, R1])
  })

  it('replay af en kendt blok flytter aldrig dens runde', () => {
    const s = [
      start(0, { type: 'thinking', thinking: '', round_key: R0 }),
      start(0, { type: 'thinking', thinking: '', round_key: R1 }), // genforbindelse sender samme blok med en anden runde
    ].reduce(streamReducer, initialStreamState())
    expect(s.blocks[0]).toMatchObject({ type: 'thinking', roundKey: R0 })
  })

  it('ældre server uden round_key giver ingen roundKey (ingen opfundet identitet)', () => {
    const s = [start(0, { type: 'thinking', thinking: '' }), start(1, { type: 'tool_use', id: 'c0', name: 'bash', input: {} })]
      .reduce(streamReducer, initialStreamState())
    expect(s.blocks.some((b) => b && 'roundKey' in b)).toBe(false)
  })

  it('gemt form bevarer samme runde som live (tænkning, tekst, kald)', () => {
    const out = foldToolResults([
      { type: 'thinking', text: 't', round_key: R0 },
      { type: 'text', text: 'Jeg læser.', phase: 'commentary', round_key: R0 },
      { type: 'tool_use', id: 'c0', name: 'bash', input: {}, round_key: R0 },
      { type: 'tool_result', tool_use_id: 'c0', status: 'done', content: 'ok', round_key: R0 },
      { type: 'thinking', text: 't2', round_key: R1 },
    ])
    expect(out.map((b) => ('roundKey' in b ? b.roundKey : undefined))).toEqual([R0, R0, R0, R1])
  })

  it('gemt uden round_key (eksisterende beskeder) får ingen roundKey', () => {
    const out = foldToolResults([{ type: 'thinking', text: 't' }, { type: 'tool_use', id: 'c0', name: 'bash', input: {} }])
    expect(out.some((b) => 'roundKey' in b)).toBe(false)
  })
})
