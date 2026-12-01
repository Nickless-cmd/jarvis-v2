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

describe('runde-tid i reduceren', () => {
  const sys = (kind: string, payload: Record<string, unknown>): StreamEvent => ({ type: 'system_event', kind, payload } as StreamEvent)
  const run = { type: 'message_start', message: { id: 'run', model: 'm', provider: 'p', lane: 'v', session_id: 's', origin: '', usage: { input_tokens: 0, output_tokens: 0 } } } as StreamEvent

  it('round_start registrerer fødslen idempotent; round_complete sætter kun den mekaniske afslutning, én gang', () => {
    const s1 = [run, sys('round_start', { run_id: 'run', round_key: R0, round_index: 0 })].reduce(streamReducer, initialStreamState())
    const startet = s1.runder![R0]!.startet
    const s2 = [sys('round_start', { run_id: 'run', round_key: R0, round_index: 0 }), sys('round_start', { run_id: 'run', round_key: R1, round_index: 1 }),
      sys('round_start', { run_id: 'run', round_key: R0, round_index: 0 })].reduce(streamReducer, s1)
    expect(s2.runder![R0]!.startet).toBe(startet)      // replay overskriver ikke
    expect(s2.aktuelRunde).toBe(R1)                     // en kendt runde gør ikke den aktuelle om
    const s3 = [start(0, { type: 'tool_use', id: 'c0', name: 'bash', input: {}, round_key: R0 }),
      sys('round_complete', { run_id: 'run', round_id: 'c0', round_key: R0, tool_use_ids: ['c0'] })].reduce(streamReducer, s2)
    expect(s3.runder![R0]!.mekaniskFaerdig).toBeTypeOf('number')
    expect(s3.runder![R1]!.mekaniskFaerdig).toBeUndefined() // runde 1 er ikke afsluttet af runde 0's round_complete
    expect(s3.blocks[0]).toMatchObject({ roundComplete: true })
  })

  it('en runde kan stå uafsluttet (ingen round_complete): den næste fødsel ændrer ikke dens tilstand', () => {
    const s = [run, sys('round_start', { run_id: 'run', round_key: R0, round_index: 0 }), sys('round_start', { run_id: 'run', round_key: R1, round_index: 1 })]
      .reduce(streamReducer, initialStreamState())
    expect(s.runder![R0]!.mekaniskFaerdig).toBeUndefined()
  })
})
