import 'fake-indexeddb/auto'
import { beforeEach, describe, expect, it } from 'vitest'
import { createLocalPasteStore, SYNCED_RETENTION_MS } from './localPasteStore'
import { getLocalPasteStore, pastePersistAllowed, pasteScopeFor, purgeLocalPastes, resetPasteStores } from './pasteScope'

beforeEach(() => resetPasteStores())

describe('pasteScopeFor', () => {
  it('server-origin + kanonisk bruger-id; afsluttende skråstreg ignoreres', () => {
    expect(pasteScopeFor('https://api.example/', 'u1')).toBe('https://api.example|u1')
    expect(pasteScopeFor('https://api.example', ' u1 ')).toBe('https://api.example|u1')
  })
  it('to servere eller to konti får forskellige scopes', () => {
    expect(pasteScopeFor('https://a', 'u1')).not.toBe(pasteScopeFor('https://b', 'u1'))
    expect(pasteScopeFor('https://a', 'u1')).not.toBe(pasteScopeFor('https://a', 'u2'))
  })
  it('mangler bruger eller server → tomt scope (lageret fejler lukket)', () => {
    expect(pasteScopeFor('https://a', '')).toBe('')
    expect(pasteScopeFor('https://a', undefined)).toBe('')
    expect(pasteScopeFor('', 'u1')).toBe('')
    expect(pasteScopeFor(undefined, undefined)).toBe('')
  })
})

describe('pastePersistAllowed — samme regel som kladde-tekst', () => {
  it.each([
    ['owner', false, true], ['owner', true, true],
    ['member', false, false], ['member', true, true],
    ['guest', false, false], [undefined, false, false],
  ])('rolle %s, desktop=%s → %s', (rolle, desktop, forventet) => {
    expect(pastePersistAllowed(rolle, desktop)).toBe(forventet)
  })
})

describe('registret', () => {
  it('samme scope + politik giver SAMME instans (Composer og chips deler hukommelses-lageret)', () => {
    expect(getLocalPasteStore('s|u1', true)).toBe(getLocalPasteStore('s|u1', true))
    expect(getLocalPasteStore('s|u1', true)).not.toBe(getLocalPasteStore('s|u2', true))
    expect(getLocalPasteStore('s|u1', true)).not.toBe(getLocalPasteStore('s|u1', false))
  })

  it('log ud rydder varigt lager for alle konti og glemmer instanserne', async () => {
    const a = getLocalPasteStore('s|u1', true)
    const b = getLocalPasteStore('s|u2', true)
    await a.put('x\n'.repeat(30))
    await b.put('y\n'.repeat(30))
    await purgeLocalPastes()
    expect(await getLocalPasteStore('s|u1', true).list()).toEqual([])
    expect(await getLocalPasteStore('s|u2', true).list()).toEqual([])
    expect(getLocalPasteStore('s|u1', true)).not.toBe(a)
  })
})

describe('oprydning kobles på første brug', () => {
  const DAG = 86_400_000

  it('en gammel BEKRÆFTET paste ryddes når lageret tages i brug — en ubekræftet gør aldrig', async () => {
    const scope = 's|ryd'
    const fortid = Date.now() - 40 * DAG
    const gammel = createLocalPasteStore({ scope, persist: true, now: () => fortid })
    const bekraeftet = (await gammel.put('a\n'.repeat(30))).paste
    await gammel.markSyncing(bekraeftet.localId)
    await gammel.markSynced(bekraeftet.localId, { serverId: 'x', reference: 'r' })
    await gammel.markSent(bekraeftet.localId)
    const draft = (await gammel.put('draft text', { draftKey: 'chat:draft' })).paste
    await gammel.markSyncing(draft.localId)
    await gammel.markSynced(draft.localId, { serverId: 'draft', reference: '[paste:draft +1 linjer]' })
    const ubekraeftet = (await gammel.put('b\n'.repeat(30))).paste // lige så gammel, men aldrig uploadet

    resetPasteStores()
    const frisk = getLocalPasteStore(scope, true) // første brug → oprydning
    await new Promise((r) => setTimeout(r, 50))
    expect(SYNCED_RETENTION_MS).toBeLessThan(40 * DAG)
    expect(await frisk.get(bekraeftet.localId)).toBeNull()
    expect((await frisk.listDraft('chat:draft'))[0]?.text).toBe('draft text')
    expect((await frisk.get(ubekraeftet.localId))?.text).toBe('b\n'.repeat(30))
  })

  it('hukommelses-lageret (medlem) kører ingen oprydning mod IndexedDB', async () => {
    resetPasteStores()
    const m = getLocalPasteStore('s|medlem', false)
    await new Promise((r) => setTimeout(r, 20))
    expect(m.mode()).toBe('memory')
  })
})
