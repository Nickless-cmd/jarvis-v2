import { describe, expect, it } from 'vitest'
import { streamReducer, initialStreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

/**
 * Serverens fremdriftsramme (21/12-2026): mens prompten samles — målt 31,3 s paa CT105 —
 * sender serveren en `working_step` med FAST tekst, saa klienten kan vise at noget sker.
 * Denne test fastholder det klient-kontrakten bygger paa: rammen sætter `workingStep` til
 * teksten, og kun for det run den hører til. Serversiden (`core/services/stream_progress.py`)
 * sender den; projektionen slipper kun netop den form igennem.
 */

const start = (id: string): StreamEvent => ({
  type: 'message_start',
  message: { id, model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
})
const progress = (run: string, elapsed: number): StreamEvent => ({
  type: 'system_event',
  kind: 'working_step',
  payload: { run_id: run, action: 'forbereder', status: 'running', detail: 'Samler kontekst…', elapsed_s: elapsed },
})
const reduce = (events: StreamEvent[]) => events.reduce(streamReducer, initialStreamState())

describe('fremdriftsramme fra serveren', () => {
  it('sætter workingStep til den faste tekst', () => {
    const s = reduce([start('run-1'), progress('run-1', 2)])
    expect(s.workingStep).toBe('Samler kontekst…')
  })

  it('en opdatering med flere sekunder beholder teksten og kaster ikke', () => {
    const s = reduce([start('run-1'), progress('run-1', 2), progress('run-1', 7), progress('run-1', 12)])
    expect(s.workingStep).toBe('Samler kontekst…')
  })

  it('en ramme for et ANDET run ændrer ikke beskrivelsen', () => {
    const s = reduce([start('run-1'), progress('andet-run', 5)])
    expect(s.workingStep).not.toBe('Samler kontekst…')
  })

  it('foerste indhold lader fremdriften staa indtil et rigtigt step afloeser den (ingen blink)', () => {
    const s = reduce([
      start('run-1'), progress('run-1', 3),
      { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } } as StreamEvent,
    ])
    expect(s.workingStep).toBe('Samler kontekst…')
  })
})
