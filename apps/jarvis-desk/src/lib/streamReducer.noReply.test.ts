/**
 * no_reply — reducer-regressioner (10/12-2026).
 *
 * Værktøjet `no_reply` afslutter en synlig tur UDEN at skrive et svar. Runtime
 * sender et `system_event(kind='no_reply')` i samme bølge som det terminale
 * udfald. Stilheden må ikke efterlade turens HOVED på skærmen: Bjørn 10/12-2026
 * — «no reply skal tage turhoved med væk ... ellers virkede det».
 *
 * Derfor kræver grenen to ting på én gang, og testene her låser begge:
 *
 *  1. `status` bliver `done`, så `streaming` (ChatView: `status === 'working'`)
 *     bliver falsk og `visTurhoved` falder i BÅDE chat- og code-fladen.
 *  2. Selve `no_reply`-kaldet fjernes fra `blocks`, så `harRunder` ikke
 *     længere tænder et hoved for en tur uden forløb at folde ud.
 *
 * Reaktionen er sporet i DB og bliver stående — det er hele pointen.
 */
import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer, type StreamState } from './streamReducer'

const fold = (s: StreamState, evs: unknown[]) =>
  evs.reduce<StreamState>((acc, e) => streamReducer(acc, e as never), s)

const start = (id: string) => ({
  type: 'message_start',
  message: { id, model: 'm', provider: 'p', lane: 'l', origin: '', usage: { input_tokens: 0, output_tokens: 0 } },
})

/** Turen kalder `no_reply` som eneste værktøj — den rene kvittering. */
const noReplyTur = (id: string, payload: Record<string, unknown> = {}) => [
  start(id),
  {
    type: 'content_block_start',
    index: 0,
    content_block: { type: 'tool_use', id: 'call-1', name: 'no_reply', input: {} },
  },
  { type: 'content_block_stop', index: 0 },
  {
    type: 'system_event',
    kind: 'no_reply',
    payload: { run_id: id, reason: 'acknowledgement', reaction: '🙏', ...payload },
  },
  { type: 'message_stop' },
]

const værktøjsNavne = (s: StreamState) =>
  s.blocks
    .filter((b) => b?.type === 'tool_use')
    .map((b) => (b as { name: string }).name)

describe('no_reply — turen slutter i stilhed uden at efterlade et hoved', () => {
  it('lukker turen: status done, intet aktivt run', () => {
    const s = fold(initialStreamState(), noReplyTur('run-A'))
    expect(s.status).toBe('done')
    expect(s.activeRunId).toBeNull()
  })

  it('fjerner no_reply-kaldet fra blokkene — så harRunder ikke tænder hovedet', () => {
    const s = fold(initialStreamState(), noReplyTur('run-A'))
    expect(værktøjsNavne(s)).toEqual([])
    expect(s.blocks).toEqual([])
  })

  it('nulstiller finalAnswerStarted (ingen hængende slutsvars-flag)', () => {
    const s = fold(initialStreamState(), [
      start('run-A'),
      { type: 'system_event', kind: 'final_answer_start', payload: { run_id: 'run-A' } },
      {
        type: 'content_block_start',
        index: 0,
        content_block: { type: 'tool_use', id: 'call-1', name: 'no_reply', input: {} },
      },
      { type: 'system_event', kind: 'no_reply', payload: { run_id: 'run-A', reaction: '🙏' } },
    ])
    expect(s.finalAnswerStarted).toBe(false)
    expect(s.status).toBe('done')
  })

  it('beholder andet arbejde i turen og fjerner KUN kontrolkaldet', () => {
    const s = fold(initialStreamState(), [
      start('run-A'),
      {
        type: 'content_block_start',
        index: 0,
        content_block: { type: 'tool_use', id: 'call-0', name: 'read_file', input: { path: 'x' } },
      },
      { type: 'content_block_stop', index: 0 },
      {
        type: 'content_block_start',
        index: 1,
        content_block: { type: 'tool_use', id: 'call-1', name: 'no_reply', input: {} },
      },
      { type: 'content_block_stop', index: 1 },
      { type: 'system_event', kind: 'no_reply', payload: { run_id: 'run-A', reaction: '🙏' } },
    ])
    expect(værktøjsNavne(s)).toEqual(['read_file'])
    expect(s.status).toBe('done')
  })

  it('et fremmed run-id ignoreres — det må ikke lukke en nyere tur', () => {
    const midt = fold(initialStreamState(), [start('run-B')])
    expect(midt.status).toBe('working')
    expect(midt.activeRunId).toBe('run-B')
    const efter = fold(midt, [
      { type: 'system_event', kind: 'no_reply', payload: { run_id: 'run-A', reaction: '🙏' } },
    ])
    expect(efter).toBe(midt)
    expect(efter.status).toBe('working')
    expect(efter.activeRunId).toBe('run-B')
  })

  it('uden run-id i payload accepteres signalet (runtime er kilden)', () => {
    const s = fold(initialStreamState(), [
      start('run-A'),
      { type: 'system_event', kind: 'no_reply', payload: { reaction: '🙏' } },
    ])
    expect(s.status).toBe('done')
    expect(s.activeRunId).toBeNull()
  })
})
