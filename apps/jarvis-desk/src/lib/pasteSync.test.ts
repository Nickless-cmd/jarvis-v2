/**
 * pasteSync — upload af lokale pastes. Lageret er det ÆGTE (fake-indexeddb); kun
 * netværksgrænsen (`post`) er injiceret, fordi den er den eksterne grænse.
 */
import 'fake-indexeddb/auto'
import { IDBFactory } from 'fake-indexeddb'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createLocalPasteStore, type LocalPasteStore } from './localPasteStore'
import { classifySyncError, syncMany, syncPaste, MAX_SYNC_ATTEMPTS } from './pasteSync'
import { StreamError } from './streamClient'

const config = { apiBaseUrl: 'https://api.example', authToken: 't' }
const stor = 'linje\n'.repeat(30)
let store: LocalPasteStore
beforeEach(() => {
  store = createLocalPasteStore({ scope: 'https://api.example|u1', persist: true, idb: new IDBFactory() })
})

const ok = (id = 'abc123', n = 30) =>
  vi.fn(async () => ({ pasteId: id, reference: `[paste:${id} +${n} linjer]`, lineCount: n }))
const sleep = vi.fn(async () => {})
const serverFejl = (status: number, retryable = true) =>
  new StreamError(status >= 500 ? 'server' : 'unknown', `HTTP ${status}`, { retryable, statusCode: status })

describe('syncPaste', () => {
  it('uploader én gang, gemmer reference + serverId og markerer synced', async () => {
    const { paste } = await store.put(stor)
    const post = ok()
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r).toEqual({ status: 'synced', reference: '[paste:abc123 +30 linjer]', serverId: 'abc123' })
    expect(post).toHaveBeenCalledTimes(1)
    expect(post).toHaveBeenCalledWith(config, stor)
    expect((await store.get(paste.localId))?.state).toBe('synced')
  })

  it('en allerede synced paste uploades ikke igen (idempotens)', async () => {
    const { paste } = await store.put(stor)
    const post = ok()
    await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('offline: intet netværkskald, pasten er failed(retryable) men uberørt lokalt', async () => {
    const { paste } = await store.put(stor)
    const post = ok()
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => false, sleep })
    expect(r).toEqual({ status: 'failed', error: 'Offline', retryable: true })
    expect(post).not.toHaveBeenCalled()
    expect((await store.get(paste.localId))?.text).toBe(stor)
    expect((await store.get(paste.localId))?.attempts).toBe(0)
  })

  it('midlertidig fejl: afgrænset genforsøg, så succes', async () => {
    const { paste } = await store.put(stor)
    const post = vi.fn()
      .mockRejectedValueOnce(serverFejl(503))
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ pasteId: 'abc123', reference: '[paste:abc123 +30 linjer]', lineCount: 30 })
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r.status).toBe('synced')
    expect(post).toHaveBeenCalledTimes(3)
    expect(sleep).toHaveBeenCalledTimes(2)
    expect((await store.get(paste.localId))?.attempts).toBe(3)
  })

  it('vedvarende fejl stopper efter MAX_SYNC_ATTEMPTS og efterlader pasten failed', async () => {
    const { paste } = await store.put(stor)
    const post = vi.fn().mockRejectedValue(serverFejl(503))
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r).toMatchObject({ status: 'failed', retryable: false })
    expect(post).toHaveBeenCalledTimes(MAX_SYNC_ATTEMPTS)
    const igen = await store.get(paste.localId)
    expect(igen?.state).toBe('failed')
    expect(igen?.text).toBe(stor) // intet er tabt
    // et nyt kald efter udtømning prøver ikke igen af sig selv …
    post.mockClear()
    expect((await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })).status).toBe('failed')
    expect(post).not.toHaveBeenCalled()
    // … men «prøv igen» åbner for nye forsøg.
    await store.resetForRetry(paste.localId)
    post.mockResolvedValueOnce({ pasteId: 'abc123', reference: '[paste:abc123 +30 linjer]', lineCount: 30 })
    expect((await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })).status).toBe('synced')
  })

  it.each([
    ['auth', new StreamError('auth', 'HTTP 401', { retryable: false, statusCode: 401 }), /Login/],
    ['413', serverFejl(413, false), /for stor/],
    ['400', serverFejl(400, false), /afviste/],
  ])('permanent fejl (%s) genforsøges ikke', async (_navn, fejl, tekst) => {
    const { paste } = await store.put(stor)
    const post = vi.fn().mockRejectedValue(fejl)
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r).toMatchObject({ status: 'failed', retryable: false })
    expect((r as { error: string }).error).toMatch(tekst)
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('ugyldigt serversvar (ingen gyldig reference) er en fejl — ikke «synced»', async () => {
    const { paste } = await store.put(stor)
    const post = vi.fn(async () => ({ pasteId: 'x', reference: 'ikke en reference', lineCount: 30 }))
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r).toMatchObject({ status: 'failed', retryable: false })
    expect((await store.get(paste.localId))?.state).toBe('failed')
  })

  it('stale-vagt: fjernes pasten MIDT i uploaden, genopstår den ikke — udfaldet er gone', async () => {
    const { paste } = await store.put(stor)
    const post = vi.fn(async () => {
      await store.remove(paste.localId) // brugeren trykker «fjern» mens POST er undervejs
      return { pasteId: 'abc123', reference: '[paste:abc123 +30 linjer]', lineCount: 30 }
    })
    const r = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    expect(r.status).toBe('gone')
    expect(await store.get(paste.localId)).toBeNull()
    expect(await store.getByServerId('abc123')).toBeNull()
  })

  it('samtidig sync af samme paste: præcis ét POST, det andet kald melder busy', async () => {
    const { paste } = await store.put(stor)
    let slip!: () => void
    const port = new Promise<void>((r) => { slip = r })
    const post = vi.fn(async () => {
      await port
      return { pasteId: 'abc123', reference: '[paste:abc123 +30 linjer]', lineCount: 30 }
    })
    const a = syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    await new Promise((r) => setTimeout(r, 20))
    const b = await syncPaste({ config, store, localId: paste.localId, post, online: () => true, sleep })
    slip()
    expect(b.status).toBe('busy')
    expect((await a).status).toBe('synced')
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('en ukendt paste er gone', async () => {
    expect((await syncPaste({ config, store, localId: 'lp_findes_ikke', post: ok(), online: () => true, sleep })).status).toBe('gone')
  })
})

describe('syncMany', () => {
  it('ens indhold uploades ÉN gang; alle instanser får samme reference, i den rækkefølge de kom', async () => {
    const a = (await store.put(stor)).paste
    const b = (await store.put('andet\n'.repeat(30))).paste
    const c = (await store.put(stor)).paste
    const post = vi.fn(async (_c: unknown, text: string) => {
      const id = text === stor ? 'hashA' : 'hashB'
      return { pasteId: id, reference: `[paste:${id} +30 linjer]`, lineCount: 30 }
    })
    const res = await syncMany({ config, store, pastes: [a, b, c], post: post as never, online: () => true, sleep })
    expect(post).toHaveBeenCalledTimes(2)
    expect([a, b, c].map((p) => (res.get(p.localId) as { reference: string }).reference)).toEqual([
      '[paste:hashA +30 linjer]', '[paste:hashB +30 linjer]', '[paste:hashA +30 linjer]',
    ])
    expect((await store.get(c.localId))?.state).toBe('synced')
  })

  it.each([false, true])('retry keeps already synced duplicate references (partial failure=%s)', async (partialFailure) => {
    const a = (await store.put(stor)).paste
    const b = (await store.put(stor)).paste
    const c = (await store.put('different text')).paste
    let fail = partialFailure
    const post = vi.fn(async (_config: unknown, text: string) => {
      if (text !== stor && fail) throw serverFejl(400, false)
      return { pasteId: text === stor ? 'same' : 'different',
        reference: `[paste:${text === stor ? 'same' : 'different'} +30 linjer]`, lineCount: 30 }
    })
    const pastes = partialFailure ? [a, b, c] : [a, b]
    const deps = { config, store, pastes, post, online: () => true, sleep }
    const first = await syncMany(deps)
    expect(first.get(b.localId)?.status).toBe('synced')
    if (partialFailure) expect(first.get(c.localId)?.status).toBe('failed')
    fail = false
    const retry = await syncMany(deps)
    expect(pastes.map((p) => retry.get(p.localId)?.status)).toEqual(pastes.map(() => 'synced'))
    expect(retry.get(b.localId)).toEqual(first.get(b.localId))
    expect(post.mock.calls.filter((call) => call[1] === stor)).toHaveLength(1)
    expect((await store.get(b.localId))?.attempts).toBe(1)
  })

  it('fejler den ene, er den anden uberørt og synced', async () => {
    const a = (await store.put(stor)).paste
    const b = (await store.put('andet\n'.repeat(30))).paste
    const post = vi.fn(async (_c: unknown, text: string) => {
      if (text === stor) throw serverFejl(400, false)
      return { pasteId: 'hashB', reference: '[paste:hashB +30 linjer]', lineCount: 30 }
    })
    const res = await syncMany({ config, store, pastes: [a, b], post: post as never, online: () => true, sleep })
    expect(res.get(a.localId)?.status).toBe('failed')
    expect(res.get(b.localId)?.status).toBe('synced')
  })
})

describe('classifySyncError', () => {
  it('rå netværksfejl er retryable og indeholder aldrig tekst', () => {
    expect(classifySyncError(new TypeError('Failed to fetch'))).toEqual({ message: 'Ingen forbindelse', retryable: true })
  })
  it('429 er retryable, 408 er retryable, 404 er ikke', () => {
    expect(classifySyncError(serverFejl(429)).retryable).toBe(true)
    expect(classifySyncError(serverFejl(408)).retryable).toBe(true)
    expect(classifySyncError(serverFejl(404, false)).retryable).toBe(false)
  })
})
