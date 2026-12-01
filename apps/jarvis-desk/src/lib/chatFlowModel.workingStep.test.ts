/**
 * Chat Modes datakilde er UÆNDRET af working-step-arbejdet (1/12-2026).
 *
 * ## Hvorfor denne test findes
 *
 * Bjørn: «Du har ændret den fælles streamReducer, selvom Chat Modes
 * præsentationsgate er uændret. Verificér derfor, at bevarelsen af
 * thinking-detail ikke ændrer Chat Modes faktiske adfærd. At komponentens
 * Chat Mode-gren er uændret er ikke tilstrækkeligt bevis, når dens datakilde
 * er ændret.»
 *
 * Det er præcis rigtigt: `workingStep` fra reduceren går gennem
 * `synthesisLines` → `visibleSynthesis` → `calmStatus`, og `calmStatus` er
 * den tekst Chat Modes skinne viser. En test der kun kigger på komponenten
 * ville ikke se den lækage.
 *
 * ## Hvad der blev målt og rettet
 *
 * Serverens thinking-details er INTERNE strenge:
 *   «Thinking via deepseek/deepseek-v4»
 *   «Tænker videre · runde 2»
 *   «Generation complete»
 *   «Grounding response from 2 capability results»
 *
 * `isMeaningfulStatus` accepterer dem ALLE fire (målt, se nedenfor), så en
 * reducer der lod `detail` fra thinking overskrive `workingStep` ville sende
 * dem direkte ind i Chat Modes synlige statuslinje. Rettelsen er at reduceren
 * fortsat rydder `workingStep` på thinking — så Chat Mode ser præcis det
 * samme som før — og at nutiden i code mode løses i præsentationen.
 *
 * Testen her værner den kontrakt: intern thinking-tekst må ALDRIG nå
 * `calmStatus`.
 */
import { describe, it, expect } from 'vitest'
import { deriveChatFlow, isMeaningfulStatus } from './chatFlowModel'
import { streamReducer, initialStreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const kør = (events: StreamEvent[]) => events.reduce(streamReducer, initialStreamState())

const start: StreamEvent = {
  type: 'message_start',
  message: {
    id: 'run-1', model: 'm', provider: 'p', lane: 'primary', session_id: 's',
    usage: { input_tokens: 0, output_tokens: 0 },
  },
}

describe('isMeaningfulStatus — de interne thinking-strenge', () => {
  // Målt: alle fire returnerer true i dag. Det er derfor reduceren SKAL
  // rydde dem, ikke præsentationslaget alene.
  const interne = [
    'Thinking via deepseek/deepseek-v4',
    'Tænker videre · runde 2',
    'Generation complete',
    'Grounding response from 2 capability results',
  ]
  it('vagten alene fanger dem IKKE — derfor rydder reduceren', () => {
    for (const s of interne) expect(isMeaningfulStatus(s)).toBe(true)
  })
})

describe('Chat Modes datakilde — thinking må ikke lække', () => {
  it('et thinking-livstegn efterlader workingStep tom, så calmStatus ikke ændres', () => {
    const s = kør([
      start,
      { type: 'system_event', kind: 'working_step', payload: { run_id: 'run-1', action: 'bash', detail: 'Bash: git status', status: 'running' } },
      { type: 'system_event', kind: 'working_step', payload: { run_id: 'run-1', action: 'thinking', detail: 'Tænker videre · runde 2', status: 'running' } },
    ] as StreamEvent[])
    // Reduceren rydder — den interne rundetælling bliver ikke en beskrivelse.
    expect(s.workingStep).toBeNull()

    const model = deriveChatFlow({
      blocks: s.blocks, workingStep: s.workingStep, finalAnswerStarted: false, status: 'working',
    })
    expect(model.calmStatus).not.toContain('Tænker videre')
    expect(model.calmStatus).not.toContain('runde 2')
    expect(model.calmStatus).not.toContain('Thinking via')
    expect(model.visibleSynthesis.join(' ')).not.toContain('runde 2')
  })

  it('en MENINGSFULD working_step når stadig Chat Modes linje (uændret vej)', () => {
    const model = deriveChatFlow({
      blocks: [], workingStep: 'Venter på to agenter', finalAnswerStarted: false, status: 'working',
    })
    expect(model.calmStatus).toContain('Venter på to agenter')
  })

  it('en fremmed run_id kan ikke ændre denne turs linje', () => {
    const s = kør([
      start,
      { type: 'system_event', kind: 'working_step', payload: { run_id: 'run-1', action: 'bash', detail: 'Læser filen', status: 'running' } },
      // En wakeup i samme session har sit eget run-id.
      { type: 'system_event', kind: 'working_step', payload: { run_id: 'run-2', action: 'bash', detail: 'Fremmed arbejde', status: 'running' } },
    ] as StreamEvent[])
    expect(s.workingStep).toBe('Læser filen')
  })
})
