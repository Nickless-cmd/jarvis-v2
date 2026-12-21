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
// UDEN run_id (bevidst): serverens egne rammer bærer det INDRE run-id, `message_start` wrapperens.
// En ramme med et andet id end `activeRunId` kasseres af reduceren — målt i klienten 21/12-2026.
const progress = (elapsed: number): StreamEvent => ({
  type: 'system_event',
  kind: 'working_step',
  payload: { action: 'forbereder', status: 'running', detail: 'Samler kontekst…', elapsed_s: elapsed },
})
const run = (id: string): StreamEvent => ({ type: 'system_event', kind: 'run', payload: { type: 'run', run_id: id } })
const reduce = (events: StreamEvent[]) => events.reduce(streamReducer, initialStreamState())

describe('fremdriftsramme fra serveren', () => {
  it('sætter workingStep til den faste tekst', () => {
    const s = reduce([start('wrapper-1'), progress(2)])
    expect(s.workingStep).toBe('Samler kontekst…')
  })

  it('virker NAAR serverens run-ramme har sat et ANDET (indre) run-id end message_start', () => {
    // Det var fejlen: message_start=wrapper-1, run=indre-1; en ramme med wrapper-id'et blev kasseret.
    const s = reduce([start('wrapper-1'), run('indre-1'), progress(2)])
    expect(s.activeRunId).toBe('indre-1')
    expect(s.workingStep).toBe('Samler kontekst…')
  })

  it('en opdatering med flere sekunder beholder teksten og kaster ikke', () => {
    const s = reduce([start('wrapper-1'), run('indre-1'), progress(2), progress(7), progress(12)])
    expect(s.workingStep).toBe('Samler kontekst…')
  })

  it('en ramme MED et fremmed run-id afvises stadig af reduceren', () => {
    const fremmed: StreamEvent = { type: 'system_event', kind: 'working_step',
      payload: { run_id: 'andet-run', action: 'forbereder', status: 'running', detail: 'Samler kontekst…', elapsed_s: 5 } }
    const s = reduce([start('wrapper-1'), run('indre-1'), fremmed])
    expect(s.workingStep).not.toBe('Samler kontekst…')
  })

  it('foerste indhold lader fremdriften staa indtil et rigtigt step afloeser den (ingen blink)', () => {
    const s = reduce([
      start('wrapper-1'), run('indre-1'), progress(3),
      { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } } as StreamEvent,
    ])
    expect(s.workingStep).toBe('Samler kontekst…')
  })
})
