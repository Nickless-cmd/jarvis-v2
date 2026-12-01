import { describe, expect, it } from 'vitest'
import { streamReducer, initialStreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

/**
 * `working_step` som levende beskrivelse — regressionskontroller (1/12-2026).
 *
 * To ting blev rettet, og begge kan ses her:
 *
 * 1. **Thinking bærer sin egen beskrivelse.** Serveren sender `detail` på et
 *    thinking-step (fx «Thinking via …»). Reduceren kastede den væk og satte
 *    `null`, så linjen faldt tilbage til datid i præcis det vindue hvor
 *    modellen tænker mellem to kald. Bjørn: «Thinking mellem værktøjskald skal
 *    kunne opdatere den levende beskrivelse.»
 * 2. **Steppet hører til et run.** `workingStep` er global i state, men
 *    beskrivelsen tilhører ÉN rundelinje. En wakeup i samme session har sit
 *    eget run-id; dens statusopdatering må ikke kunne ændre en anden rundes
 *    linje.
 */

const start = (id: string): StreamEvent => ({
  type: 'message_start',
  message: { id, model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
})
const system = (kind: string, payload: Record<string, unknown>): StreamEvent =>
  ({ type: 'system_event', kind, payload })
const reduce = (events: StreamEvent[]) => events.reduce(streamReducer, initialStreamState())

describe('working_step — thinking som aktiv beskrivelse', () => {
  it('thinking MED detail opdaterer linjen i stedet for at rydde den', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Bash: git status', status: 'running' }),
      system('working_step', { run_id: 'r1', action: 'thinking', detail: 'Tænker videre · runde 2' }),
    ])
    expect(s.workingStep).toBe('Tænker videre · runde 2')
  })

  it('et bart livstegn UDEN detail rydder stadig en gammel etiket', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Bash: ls' }),
      system('working_step', { run_id: 'r1', action: 'thinking' }),
    ])
    expect(s.workingStep).toBeNull()
  })
})

describe('working_step — steppet hører til sit run', () => {
  it('et step fra et FREMMEDE run ændrer ikke den aktive rundes linje', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'thinking', detail: 'Min egen runde' }),
      system('working_step', { run_id: 'r2', action: 'thinking', detail: 'Fremmed runde' }),
    ])
    expect(s.workingStep).toBe('Min egen runde')
  })

  it('et step uden run_id bevares — ældre replay har intet at kontrollere imod', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { action: 'thinking', detail: 'Uden run-id' }),
    ])
    expect(s.workingStep).toBe('Uden run-id')
  })

  it('et tool-step fra et fremmed run rører heller ikke blokkene', () => {
    const s = reduce([
      start('r1'),
      { type: 'content_block_start', index: 0,
        content_block: { type: 'tool_use', id: 'tu1', name: 'bash', input: {} } },
      system('working_step', { run_id: 'r2', tool_id: 'tu1', status: 'done', result: 'fremmed' }),
    ])
    const b = s.blocks[0]
    expect(b && b.type === 'tool_use' ? b.status : null).not.toBe('done')
  })
})
