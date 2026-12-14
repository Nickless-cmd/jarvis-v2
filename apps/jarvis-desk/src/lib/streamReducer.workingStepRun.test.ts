import { describe, expect, it } from 'vitest'
import { streamReducer, initialStreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

/**
 * `working_step` som levende beskrivelse — regressionskontroller (1/12-2026).
 *
 * ## Hvad der blev målt, og hvad det kostede
 *
 * Den første version af denne fil hævdede at et thinking-step MED `detail`
 * skulle opdatere linjen. Det blev rullet tilbage efter en måling:
 *
 * Serverens thinking-details er INTERNE strenge — «Thinking via deepseek/…»,
 * «Tænker videre · runde N», «Generation complete», «Grounding response from N
 * capability results». `isMeaningfulStatus` accepterer dem ALLE fire (målt,
 * se `chatFlowModel.workingStep.test.ts`). Lod reduceren dem igennem, ville
 * de lække ind i code modes rundelinje OG i Chat Modes synlige statuslinje,
 * som læser samme `workingStep` gennem `synthesisLines` → `calmStatus`.
 *
 * Bjørns krav («Thinking mellem værktøjskald skal kunne opdatere den levende
 * beskrivelse») opfyldes derfor i PRÆSENTATIONEN: når intet kald kører, står
 * linjen i nutid som «Tænker» — se `RaekkeTranskript.tsx`. Reduceren rydder,
 * og det er dét der gør Chat Modes datakilde uændret.
 *
 * ## Det andet fund, som STÅR
 *
 * Steppet hører til et run. `workingStep` er global i state, men beskrivelsen
 * tilhører ÉN rundelinje; en wakeup i samme session har sit eget run-id.
 */

const start = (id: string): StreamEvent => ({
  type: 'message_start',
  message: { id, model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
})
const system = (kind: string, payload: Record<string, unknown>): StreamEvent =>
  ({ type: 'system_event', kind, payload })
const reduce = (events: StreamEvent[]) => events.reduce(streamReducer, initialStreamState())

describe('working_step — thinking rydder beskrivelsen', () => {
  it('et thinking-step MED intern detail rydder linjen (den må ikke lække)', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Bash: git status', status: 'running' }),
      system('working_step', { run_id: 'r1', action: 'thinking', detail: 'Tænker videre · runde 2' }),
    ])
    // Den interne rundetælling bliver ALDRIG en beskrivelse.
    expect(s.workingStep).toBeNull()
  })

  it('et bart livstegn UDEN detail rydder også en gammel etiket', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Bash: ls' }),
      system('working_step', { run_id: 'r1', action: 'thinking' }),
    ])
    expect(s.workingStep).toBeNull()
  })

  it('et MENINGSFULDT step (ikke thinking) bæres fortsat', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Læser RaekkeTranskript.tsx', status: 'running' }),
    ])
    expect(s.workingStep).toBe('Læser RaekkeTranskript.tsx')
  })
})

describe('working_step — steppet hører til sit run', () => {
  it('et step fra et FREMMEDE run ændrer ikke den aktive rundes linje', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { run_id: 'r1', action: 'bash', detail: 'Min egen runde' }),
      system('working_step', { run_id: 'r2', action: 'bash', detail: 'Fremmed runde' }),
    ])
    expect(s.workingStep).toBe('Min egen runde')
  })

  it('et step uden run_id bevares — ældre replay har intet at kontrollere imod', () => {
    const s = reduce([
      start('r1'),
      system('working_step', { action: 'bash', detail: 'Uden run-id' }),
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
