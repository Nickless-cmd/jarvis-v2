/**
 * Reaktionen skal ramme den boble Desk viser — også før turen er persisteret.
 *
 * Bjørn 10/12-2026: «i desk lander den først når turen er slut». Årsagen var
 * ikke serveren: `react_to_message` rapporterer serverens `message-…`-id,
 * mens Desk's optimistiske brugerboble hedder `u-<ts>` indtil turen slutter.
 * Uden bindingen fandt emojiet ingen boble og dukkede først op da DB-poll'en
 * havde givet beskeden sit server-id.
 */
import { describe, expect, it } from 'vitest'
import { levendeReaktionForUkendtBesked } from './liveReaktion'

describe('levende reaktion — bindes til den boble der mangler server-id', () => {
  it('returnerer emojiet naar praecis én noegle er ukendt', () => {
    const live = { 'message-abc': '😄' }
    expect(levendeReaktionForUkendtBesked(live, ['message-old', 'u-1733900000000'])).toBe('😄')
  })

  it('returnerer intet naar alle noegler kendes — saa ejer DB-pollingen den', () => {
    const live = { 'message-abc': '😄' }
    expect(levendeReaktionForUkendtBesked(live, ['message-abc', 'u-1'])).toBeUndefined()
  })

  it('returnerer intet ved tvetydighed — to ukendte er ikke ét svar', () => {
    const live = { 'message-a': '😄', 'message-b': '🤔' }
    expect(levendeReaktionForUkendtBesked(live, ['u-1'])).toBeUndefined()
  })

  it('taaler at der ingen levende reaktion er', () => {
    expect(levendeReaktionForUkendtBesked(undefined, ['u-1'])).toBeUndefined()
    expect(levendeReaktionForUkendtBesked({}, ['u-1'])).toBeUndefined()
  })

  it('en tilbagetrukket reaktion (tom streng) bindes ikke som emoji', () => {
    const live = { 'message-abc': '' }
    expect(levendeReaktionForUkendtBesked(live, ['u-1'])).toBe('')
  })
})
