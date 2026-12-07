import 'fake-indexeddb/auto'
import { beforeEach, describe, expect, it } from 'vitest'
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
