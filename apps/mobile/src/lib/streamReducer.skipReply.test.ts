/**
 * Skip-reply v2 — reducer-regressioner (GPT's PR #29-review, P2).
 *
 * `reply_skipped` må kun afslutte den tur, hvis egen `message_start` bar
 * `run_id="skipped"` (`skipTur`-markøren). Et forsinket eller fremmed skip
 * har ikke markøren og ignoreres, så det ikke kan lukke et nyere aktivt
 * run. Sentinel'et alene er ikke korrelation nok.
 *
 * Mobilen har ingen `client_turn_start`/`follow_start` — markøren er den
 * eneste binding mellem skip'et og turen.
 */
import { initialStreamState, streamReducer, type StreamState } from './streamReducer'

const fold = (s: StreamState, evs: unknown[]) =>
  evs.reduce<StreamState>((acc, e) => streamReducer(acc, e as never), s)

const start = (id: string) => ({
  type: 'message_start',
  message: { id, model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
})

const tekstTur = (id: string, tekst: string) => [
  start(id),
  { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } },
  { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: tekst } },
]

const skipTur = () => [
  start('skipped'),
  { type: 'system_event', kind: 'reply_skipped', payload: { reason: 'ren kvittering', reaction: '', message_id: 'm-1', reaction_registered: false } },
  { type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { input_tokens: 0, output_tokens: 0 } },
  { type: 'message_stop' },
]

const tekstIndhold = (s: StreamState) =>
  s.blocks.filter((b) => b?.type === 'text').map((b) => (b as { text: string }).text)

it('normal → skip → skip → normal: ingen tom boble, ingen sammenblanding', () => {
  const efterNormal = fold(initialStreamState(), [
    ...tekstTur('run-A', 'Svar fra tur A.'),
    { type: 'message_stop' },
  ])
  expect(efterNormal.status).toBe('done')
  expect(tekstIndhold(efterNormal)).toEqual(['Svar fra tur A.'])

  // Et skip er en ny tur uden indhold: live-blokkene ryddes, status done,
  // intet nyt indhold — det persisterede svar ligger i chat-historikken.
  const efterSkip1 = fold(efterNormal, skipTur())
  expect(efterSkip1.status).toBe('done')
  expect(efterSkip1.activeRunId).toBeNull()
  expect(efterSkip1.skipTur).toBe(false)
  expect(efterSkip1.blocks).toEqual([])

  const efterSkip2 = fold(efterSkip1, skipTur())
  expect(efterSkip2.status).toBe('done')
  expect(efterSkip2.activeRunId).toBeNull()
  expect(efterSkip2.blocks).toEqual([])

  const efterNormalB = fold(efterSkip2, [
    ...tekstTur('run-B', 'Svar fra tur B.'),
    { type: 'message_stop' },
  ])
  expect(tekstIndhold(efterNormalB)).toEqual(['Svar fra tur B.'])
  expect(efterNormalB.status).toBe('done')
})

it('forsinket skip under et nyt reelt run ignoreres', () => {
  const midt = fold(initialStreamState(), [...tekstTur('run-B', 'Svar fra tur B.')])
  expect(midt.status).toBe('working')
  expect(midt.activeRunId).toBe('run-B')
  // Et lone reply_skipped uden forudgående skip-message_start: markøren
  // er falsk (et reelt run-id ryddede den), så intet sker.
  const efter = fold(midt, [
    { type: 'system_event', kind: 'reply_skipped', payload: { reason: 'stale', reaction: '', message_id: 'm-0', reaction_registered: false } },
  ])
  expect(efter).toBe(midt)
  expect(efter.status).toBe('working')
  expect(efter.activeRunId).toBe('run-B')
  expect(tekstIndhold(efter)).toEqual(['Svar fra tur B.'])
})

it('reply_skipped uden skip-message_start efter en afsluttet tur ignoreres', () => {
  const efterNormal = fold(initialStreamState(), [
    ...tekstTur('run-A', 'Svar fra tur A.'),
    { type: 'message_stop' },
  ])
  expect(efterNormal.status).toBe('done')
  const efter = fold(efterNormal, [
    { type: 'system_event', kind: 'reply_skipped', payload: { reason: 'stale', reaction: '', message_id: 'm-0', reaction_registered: false } },
  ])
  expect(efter).toBe(efterNormal)
})

it('skip-message_start tæller IKKE som samme run', () => {
  const efterNormal = fold(initialStreamState(), [
    ...tekstTur('run-A', 'Svar fra tur A.'),
    { type: 'message_stop' },
  ])
  const s = fold(efterNormal, [start('skipped')])
  expect(s.status).toBe('working')
  expect(s.skipTur).toBe(true)
  // Ny tur: uret starter forfra, live-blokkene ryddes.
  expect(s.blocks).toEqual([])
  // Et reelt run-id bagefter rydder markøren igen.
  const s2 = fold(s, [start('run-C')])
  expect(s2.skipTur).toBe(false)
})

it('skip nulstiller finalAnswerStarted (ingen hængende slutsvars-flag)', () => {
  const efterNormal = fold(initialStreamState(), [
    ...tekstTur('run-A', 'Svar fra tur A.'),
    { type: 'system_event', kind: 'final_answer_start', payload: { run_id: 'run-A' } },
    { type: 'message_stop' },
  ])
  expect(efterNormal.finalAnswerStarted).toBe(true)
  const efterSkip = fold(efterNormal, skipTur())
  expect(efterSkip.finalAnswerStarted).toBe(false)
})
