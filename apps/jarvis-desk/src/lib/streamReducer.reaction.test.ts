/**
 * Reaktionen skal lande på skærmen med det samme — ikke ved næste poll.
 *
 * Bjørn 10/12-2026: «Emojien lander stadig først når turen er slut». Serveren
 * sender nu et `reaction`-event i samme bølge som `react_to_message` blev
 * kørt; SSE-v2 pakker ukendte navne som `system_event` med kind = navnet, så
 * det er den form reduceren ser. Uden denne gren stod emojiet usynligt i op
 * til 3 sekunder — eller til turen sluttede.
 */
import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'

const reaktion = (payload: Record<string, unknown>) =>
  ({ type: 'system_event', kind: 'reaction', payload }) as never

describe('reaction — emojiet lander straks', () => {
  it('sætter emojiet på besked-id’et fra eventet', () => {
    const efter = streamReducer(initialStreamState(), reaktion({
      message_id: 'm-1', reaction: '🤔', revision: 1,
    }))
    expect(efter.liveReaktioner).toEqual({ 'm-1': '🤔' })
  })

  it('en tom reaktion fjerner emojiet igen', () => {
    const sat = streamReducer(initialStreamState(), reaktion({
      message_id: 'm-1', reaction: '🤔', revision: 1,
    }))
    const fjernet = streamReducer(sat, reaktion({
      message_id: 'm-1', reaction: '', revision: 2,
    }))
    expect(fjernet.liveReaktioner).toEqual({})
  })

  it('et event uden message_id rører ikke tilstanden', () => {
    const foer = initialStreamState()
    const efter = streamReducer(foer, reaktion({ reaction: '🤔' }))
    expect(efter).toBe(foer)
  })

  it('to beskeder får hver sit emoji', () => {
    let s = streamReducer(initialStreamState(), reaktion({
      message_id: 'm-1', reaction: '🤔', revision: 1,
    }))
    s = streamReducer(s, reaktion({ message_id: 'm-2', reaction: '😄', revision: 1 }))
    expect(s.liveReaktioner).toEqual({ 'm-1': '🤔', 'm-2': '😄' })
  })
})
