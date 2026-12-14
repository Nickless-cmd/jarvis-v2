/**
 * pasteResolution — lokalt først, så server. Lageret er det ægte (fake-indexeddb);
 * serverkaldet (`fetcher`) er den eksterne grænse.
 */
import 'fake-indexeddb/auto'
import { IDBFactory } from 'fake-indexeddb'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createLocalPasteStore, type LocalPasteStore } from './localPasteStore'
import { PasteResolveError, resolvePaste } from './pasteResolution'
import { StreamError } from './streamClient'

const config = { apiBaseUrl: 'https://api.example', authToken: 't' }
const stor = 'linje\n'.repeat(30)
let store: LocalPasteStore
let idb: IDBFactory
beforeEach(() => {
  idb = new IDBFactory()
  store = createLocalPasteStore({ scope: 'https://api.example|u1', persist: true, idb })
})

async function synced(text = stor, serverId = 'abc123') {
  const { paste } = await store.put(text)
  await store.markSyncing(paste.localId)
  await store.markSynced(paste.localId, { serverId, reference: `[paste:${serverId} +30 linjer]` })
  return paste
}

const server = (text = 'fra serveren') => vi.fn(async () => ({ id: 'x', text, lineCount: 1, createdAt: '' }))

describe('lokalt først', () => {
  it('en lokalt kendt paste vises UDEN netværkskald', async () => {
    await synced()
    const fetcher = server()
    const r = await resolvePaste({ config, store, pasteId: 'abc123', fetcher })
    expect(r).toEqual({ text: stor, source: 'local' })
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('lokal hit kræver ikke engang en config (offline og uden forbindelse)', async () => {
    await synced()
    const r = await resolvePaste({ store, pasteId: 'abc123', fetcher: server() })
    expect(r.source).toBe('local')
  })

  it('efter en «genstart» er den stadig lokal (varigt lager)', async () => {
    await synced()
    const igen = createLocalPasteStore({ scope: store.scope, persist: true, idb }) // ny instans, SAMME database
    const fetcher = server()
    const r = await resolvePaste({ config, store: igen, pasteId: 'abc123', fetcher })
    expect(r.source).toBe('local')
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('cache-miss → ét autoriseret serverkald', async () => {
    const fetcher = server('hentet')
    const r = await resolvePaste({ config, store, pasteId: 'ukendt', fetcher })
    expect(r).toEqual({ text: 'hentet', source: 'server' })
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher).toHaveBeenCalledWith(config, 'ukendt')
  })

  it('en andens lokale paste er ikke lokalt tilgængelig for mig (scope) → serveren afgør', async () => {
    await synced()
    const andens = createLocalPasteStore({ scope: 'https://api.example|u2', persist: true, idb })
    const fetcher = vi.fn(async () => { throw new StreamError('forbidden', 'HTTP 404', { retryable: false, statusCode: 404 }) })
    await expect(resolvePaste({ config, store: andens, pasteId: 'abc123', fetcher })).rejects.toMatchObject({ kind: 'missing' })
  })

  it('uden store (ikke logget ind endnu) falder den til serveren', async () => {
    const fetcher = server('x')
    expect((await resolvePaste({ config, store: null, pasteId: 'p1', fetcher })).source).toBe('server')
  })
})

describe('samtidige opslag og fejl', () => {
  it('samtidige opslag af samme reference deles om ÉT kald', async () => {
    let slip!: () => void
    const port = new Promise<void>((r) => { slip = r })
    const fetcher = vi.fn(async () => { await port; return { id: 'p', text: 'delt', lineCount: 1, createdAt: '' } })
    const alle = Promise.all([1, 2, 3, 4].map(() => resolvePaste({ config, store, pasteId: 'p', fetcher })))
    await new Promise((r) => setTimeout(r, 10))
    slip()
    const res = await alle
    expect(res.every((r) => r.text === 'delt')).toBe(true)
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it.each([false, true])('different credentials never share an in-flight response (store=%s)', async (withStore) => {
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const ownerFetch = vi.fn(async () => {
      await gate
      return { id: 'auth-boundary', text: 'owner-only fixture', lineCount: 1, createdAt: '' }
    })
    const otherFetch = vi.fn(async () => {
      throw new StreamError('forbidden', 'denied', { statusCode: 403, retryable: false })
    })
    const localStore = withStore ? store : null
    const first = resolvePaste({ config, store: localStore, pasteId: 'auth-boundary', fetcher: ownerFetch })
    await vi.waitFor(() => expect(ownerFetch).toHaveBeenCalledTimes(1))
    const second = resolvePaste({
      config: { ...config, authToken: 'different-test-credential' },
      store: localStore, pasteId: 'auth-boundary', fetcher: otherFetch,
    }).catch((error: unknown) => error)
    await new Promise((resolve) => setTimeout(resolve, 10))
    release()
    expect(await first).toEqual({ text: 'owner-only fixture', source: 'server' })
    expect(await second).toMatchObject({ kind: 'unauthorized' })
    expect(otherFetch).toHaveBeenCalledTimes(1)
  })

  it('efter et fejlet kald kan et nyt forsøg lykkes (intet hænger i inflight)', async () => {
    const fetcher = vi.fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ id: 'p', text: 'nu', lineCount: 1, createdAt: '' })
    await expect(resolvePaste({ config, store, pasteId: 'p', fetcher })).rejects.toMatchObject({ kind: 'network' })
    expect((await resolvePaste({ config, store, pasteId: 'p', fetcher })).text).toBe('nu')
  })

  it.each([
    ['404 → missing', new StreamError('unknown', 'x', { retryable: false, statusCode: 404 }), 'missing'],
    ['401 → unauthorized', new StreamError('auth', 'x', { retryable: false, statusCode: 401 }), 'unauthorized'],
    ['403 → unauthorized', new StreamError('forbidden', 'x', { retryable: false, statusCode: 403 }), 'unauthorized'],
    ['netværk → network', new TypeError('Failed to fetch'), 'network'],
  ])('%s', async (_n, fejl, kind) => {
    const fetcher = vi.fn(async () => { throw fejl })
    const e = await resolvePaste({ config, store, pasteId: 'p', fetcher }).catch((x) => x)
    expect(e).toBeInstanceOf(PasteResolveError)
    expect(e.kind).toBe(kind)
  })

  it.each([['tom tekst', ''], ['ingen tekst', undefined]])('beskadiget svar (%s) → corrupt', async (_n, text) => {
    const fetcher = vi.fn(async () => ({ id: 'p', text: text as string, lineCount: 0, createdAt: '' }))
    await expect(resolvePaste({ config, store, pasteId: 'p', fetcher })).rejects.toMatchObject({ kind: 'corrupt' })
  })

  it('fejlmeddelelser indeholder aldrig pastens indhold', async () => {
    await synced('HEMMELIG-SENTINEL\n'.repeat(30), 'zzz')
    const fetcher = vi.fn(async () => { throw new TypeError('Failed to fetch') })
    const e = await resolvePaste({ config, store, pasteId: 'ukendt', fetcher }).catch((x) => x)
    expect(String(e.message)).not.toContain('HEMMELIG')
  })
})
