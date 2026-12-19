import { describe, expect, it } from 'vitest'
import { agentErAktiv, agentSkalStaaFremme } from './agentSynlighed'

describe('agent visibility', () => {
  it.each(['active', ' queued ', 'PLANNED'])('shows and animates active %s', (s) => {
    expect(agentSkalStaaFremme(s)).toBe(true); expect(agentErAktiv(s)).toBe(true)
  })
  it.each(['completed', 'success', 'done', '', undefined])('hides completed/empty %s', (s) => expect(agentSkalStaaFremme(s)).toBe(false))
  it('shows failures and unknown future statuses without animating them', () => {
    expect(agentSkalStaaFremme('failed')).toBe(true); expect(agentErAktiv('failed')).toBe(false)
    expect(agentSkalStaaFremme('new-runtime-state')).toBe(true)
  })
})
