/**
 * localPasteStore — IndexedDB-baseret, local-first paste-lager.
 *
 * Testene kører mod en ÆGTE IndexedDB-implementation (`fake-indexeddb`), ikke mod
 * en mock af vores egne funktioner. «Reload» simuleres ved at oprette en NY
 * store-instans på SAMME IDBFactory: databasen overlever, ligesom i en browser.
 */
import 'fake-indexeddb/auto'
import { IDBFactory, IDBObjectStore } from 'fake-indexeddb'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  contentHashFor,
  createLocalPasteStore,
  newLocalId,
  purgeAllLocalPastes,
  type LocalPasteEvent,
} from './localPasteStore'
import { pasteLineCount } from './pasteStore'

const SCOPE_A = 'https://api.example|user-a'
const SCOPE_B = 'https://api.example|user-b'
const DRAFT = 'chat:s1'

let idb: IDBFactory
beforeEach(() => {
  idb = new IDBFactory()
})
afterEach(() => {
  vi.restoreAllMocks()
})

const store = (over: Partial<Parameters<typeof createLocalPasteStore>[0]> = {}) =>
  createLocalPasteStore({ scope: SCOPE_A, persist: true, idb, ...over })

const stor = 'linje\n'.repeat(30)

/** Hvor mange rækker ligger der RÅT i IndexedDB — uden om store-laget. */
async function raaRaekker(factory: IDBFactory): Promise<number> {
  return await new Promise((resolve) => {
    const open = factory.open('jarvis-desk-paste')
    open.onupgradeneeded = () => resolve(0) // databasen fandtes ikke
    open.onsuccess = () => {
      const db = open.result
      if (!db.objectStoreNames.contains('pastes')) { db.close(); resolve(0); return }
      const c = db.transaction('pastes').objectStore('pastes').count()
      c.onsuccess = () => { db.close(); resolve(c.result) }
    }
    open.onerror = () => resolve(-1)
  })
}

describe('persistens og genstart', () => {
  it('en paste overlever en «genstart» (ny store-instans på samme database)', async () => {
    const a = store()
    const { paste, durable } = await a.put(stor, { draftKey: DRAFT })
    expect(durable).toBe(true)
    expect(a.mode()).toBe('persistent')

    const b = store() // genstart
    const igen = await b.get(paste.localId)
    expect(igen?.text).toBe(stor)
    expect(igen?.state).toBe('local')
    expect(igen?.draftKey).toBe(DRAFT)
    expect(await b.listDraft(DRAFT)).toHaveLength(1)
  })

  it('teksten gemmes tegn for tegn: unicode, CRLF, tomme linjer, efterfølgende newline', async () => {
    const s = store()
    const tekst = 'æøå ÆØÅ 🙂 日本語\r\nlinje2\r\n\r\n\ttab  mellemrum  \n'
    const { paste } = await s.put(tekst)
    const hentet = await store().get(paste.localId)
    expect(hentet?.text).toBe(tekst)
    expect(hentet?.charCount).toBe(tekst.length)
    expect(hentet?.lineCount).toBe(pasteLineCount(tekst))
  })

  it('en stor paste (1 MB) gemmes og læses uændret', async () => {
    const stort = ('x'.repeat(99) + '\n').repeat(10_000)
    const { paste, durable } = await store().put(stort)
    expect(durable).toBe(true)
    expect((await store().get(paste.localId))?.text.length).toBe(stort.length)
  })
})

describe('forudgenereret id og hukommelses-markering', () => {
  it('put() bruger et forudgenereret localId, så en chip kan vises straks', async () => {
    const id = newLocalId()
    const { paste } = await store().put(stor, { localId: id })
    expect(paste.localId).toBe(id)
    expect((await store().get(id))?.text).toBe(stor)
  })

  it('isMemoryOnly er sand for policy-/fejl-pastes og falsk for varigt gemte', async () => {
    const varig = store()
    const a = (await varig.put(stor)).paste
    expect(varig.isMemoryOnly(a.localId)).toBe(false)
    const mem = store({ persist: false })
    const b = (await mem.put(stor)).paste
    expect(mem.isMemoryOnly(b.localId)).toBe(true)
  })
})

describe('identitet og idempotens', () => {
  it('contentHash er deterministisk og afhænger af scope', async () => {
    const a1 = await contentHashFor(SCOPE_A, stor)
    expect(await contentHashFor(SCOPE_A, stor)).toBe(a1)
    expect(await contentHashFor(SCOPE_B, stor)).not.toBe(a1)
    expect(await contentHashFor(SCOPE_A, stor + 'x')).not.toBe(a1)
    expect(a1).toMatch(/^[0-9a-f]{16,64}$/)
  })

  it('to ens pastes i samme kladde bliver to instanser i den rækkefølge de kom — samme contentHash', async () => {
    const s = store()
    const første = (await s.put(stor, { draftKey: DRAFT })).paste
    const anden = (await s.put('anden\n'.repeat(30), { draftKey: DRAFT })).paste
    const tredje = (await s.put(stor, { draftKey: DRAFT })).paste
    expect(new Set([første.localId, anden.localId, tredje.localId]).size).toBe(3)
    expect(tredje.contentHash).toBe(første.contentHash)
    const kladde = await s.listDraft(DRAFT)
    expect(kladde.map((p) => p.localId)).toEqual([første.localId, anden.localId, tredje.localId])
  })

  it('samtidige put() beholder den rækkefølge de blev kaldt i (seq fastlægges før første await)', async () => {
    const s = store()
    const tekster = Array.from({ length: 8 }, (_, i) => `${i}\n`.repeat(30))
    const res = await Promise.all(tekster.map((t) => s.put(t, { draftKey: DRAFT })))
    const kladde = await s.listDraft(DRAFT)
    expect(kladde.map((p) => p.text)).toEqual(tekster)
    expect(kladde.map((p) => p.localId)).toEqual(res.map((r) => r.paste.localId))
    expect(new Set(kladde.map((p) => p.seq)).size).toBe(8)
  })

  it('samtidige put() ødelægger ikke noget og giver unikke instanser', async () => {
    const s = store()
    const alle = await Promise.all(Array.from({ length: 12 }, () => s.put(stor, { draftKey: DRAFT })))
    expect(new Set(alle.map((r) => r.paste.localId)).size).toBe(12)
    expect(await s.listDraft(DRAFT)).toHaveLength(12)
  })
})

describe('scope: konto/server/kladde', () => {
  it('en anden konto kan hverken læse, liste, slå op via serverId eller slette', async () => {
    const a = store()
    const { paste } = await a.put(stor, { draftKey: DRAFT })
    await a.markSyncing(paste.localId)
    await a.markSynced(paste.localId, { serverId: 'abc123', reference: '[paste:abc123 +30 linjer]' })

    const b = store({ scope: SCOPE_B })
    expect(await b.get(paste.localId)).toBeNull()
    expect(await b.getByServerId('abc123')).toBeNull()
    expect(await b.listDraft(DRAFT)).toEqual([])
    expect(await b.list()).toEqual([])
    await b.remove(paste.localId) // må ikke kunne ramme A's række
    await b.clearScope()
    expect((await a.get(paste.localId))?.text).toBe(stor)
  })

  it('clearScope rydder kun egen konto; purgeAll rydder alt (logout/kontoskifte)', async () => {
    const a = store()
    const b = store({ scope: SCOPE_B })
    await a.put(stor)
    await b.put(stor)
    await a.clearScope()
    expect(await a.list()).toEqual([])
    expect(await b.list()).toHaveLength(1)
    await purgeAllLocalPastes({ idb })
    expect(await store({ scope: SCOPE_B }).list()).toEqual([])
    expect(await raaRaekker(idb)).toBe(0)
  })

  it('en kladde-nøgle er sit eget område: en anden samtales kladde ser ikke pastes', async () => {
    const s = store()
    await s.put(stor, { draftKey: 'chat:s1' })
    expect(await s.listDraft('chat:s2')).toEqual([])
    expect(await s.listDraft('chat:s1')).toHaveLength(1)
  })

  it('tomt scope fejler LUKKET: der skrives aldrig til IndexedDB', async () => {
    const s = store({ scope: '' })
    const r = await s.put(stor)
    expect(r.durable).toBe(false)
    expect(s.mode()).toBe('memory')
    expect((await s.get(r.paste.localId))?.text).toBe(stor) // brugbar i hukommelsen
    expect(await raaRaekker(idb)).toBe(0)
  })
})

describe('politik og fejl i lageret — aldrig en falsk påstand om varighed', () => {
  it('persist=false (medlem på web) → kun hukommelse, intet i IndexedDB, durable=false', async () => {
    const s = store({ persist: false })
    const r = await s.put(stor)
    expect(r.durable).toBe(false)
    expect(s.mode()).toBe('memory')
    expect((await s.get(r.paste.localId))?.text).toBe(stor)
    expect(await raaRaekker(idb)).toBe(0)
    expect(await store({ persist: false }).get(r.paste.localId)).toBeNull() // «genstart» mister den, ærligt
  })

  it('IndexedDB utilgængelig (idb=null) → hukommelse + observerbar hændelse', async () => {
    const events: LocalPasteEvent[] = []
    const s = store({ idb: null })
    s.onEvent((e) => events.push(e))
    const r = await s.put(stor)
    expect(r.durable).toBe(false)
    expect(s.mode()).toBe('memory')
    expect(events.some((e) => e.type === 'storage-unavailable')).toBe(true)
    expect((await s.get(r.paste.localId))?.text).toBe(stor)
  })

  it('kvote/skrivefejl → teksten bevares i hukommelsen, durable=false, hændelse uden tekst', async () => {
    const hemmelig = 'HEMMELIG-SENTINEL-' + 'x\n'.repeat(30)
    const events: LocalPasteEvent[] = []
    const s = store()
    s.onEvent((e) => events.push(e))
    vi.spyOn(IDBObjectStore.prototype, 'put').mockImplementation(() => {
      throw new DOMException('quota', 'QuotaExceededError')
    })
    const r = await s.put(hemmelig, { draftKey: DRAFT })
    expect(r.durable).toBe(false)
    expect(r.storageError).toBe('QuotaExceededError')
    expect((await s.get(r.paste.localId))?.text).toBe(hemmelig)
    expect((await s.listDraft(DRAFT)).map((p) => p.localId)).toContain(r.paste.localId)
    const fejl = events.find((e) => e.type === 'storage-error')
    expect(fejl).toBeTruthy()
    expect(JSON.stringify(events)).not.toContain('HEMMELIG-SENTINEL')
  })

  it('en fejl ændrer ikke allerede persisterede pastes', async () => {
    const s = store()
    const god = (await s.put(stor)).paste
    vi.spyOn(IDBObjectStore.prototype, 'put').mockImplementation(() => {
      throw new DOMException('quota', 'QuotaExceededError')
    })
    await s.put('ny\n'.repeat(30))
    vi.restoreAllMocks()
    expect((await store().get(god.localId))?.text).toBe(stor)
  })
})

describe('livscyklus: local → syncing → synced / failed', () => {
  it('normal vej: attempts tælles, reference og serverId gemmes, getByServerId finder den', async () => {
    const s = store()
    const { paste } = await s.put(stor, { draftKey: DRAFT })
    const syncing = await s.markSyncing(paste.localId)
    expect(syncing?.state).toBe('syncing')
    expect(syncing?.attempts).toBe(1)
    const synced = await s.markSynced(paste.localId, { serverId: 'abc123', reference: '[paste:abc123 +30 linjer]' })
    expect(synced?.state).toBe('synced')
    expect(synced?.serverId).toBe('abc123')
    expect(synced?.reference).toBe('[paste:abc123 +30 linjer]')
    expect((await s.getByServerId('abc123'))?.localId).toBe(paste.localId)
    expect((await store().get(paste.localId))?.state).toBe('synced') // også efter genstart
  })

  it('fejl: failed bærer årsagen; nyt forsøg tæller attempts videre', async () => {
    const s = store()
    const { paste } = await s.put(stor)
    await s.markSyncing(paste.localId)
    const f = await s.markFailed(paste.localId, 'HTTP 503')
    expect(f?.state).toBe('failed')
    expect(f?.lastError).toBe('HTTP 503')
    expect((await s.markSyncing(paste.localId))?.attempts).toBe(2)
  })

  it('forældet resultat: en paste der er slettet midt i sync genoplives ikke af markSynced', async () => {
    const s = store()
    const { paste } = await s.put(stor)
    await s.markSyncing(paste.localId)
    await s.remove(paste.localId)
    expect(await s.markSynced(paste.localId, { serverId: 'x', reference: '[paste:x +30 linjer]' })).toBeNull()
    expect(await s.get(paste.localId)).toBeNull()
  })

  it('markSynced kræver at der faktisk er et sync i gang (ingen spring fra local)', async () => {
    const s = store()
    const { paste } = await s.put(stor)
    expect(await s.markSynced(paste.localId, { serverId: 'x', reference: 'r' })).toBeNull()
    expect((await s.get(paste.localId))?.state).toBe('local')
  })

  it('en sync der allerede kører kan ikke startes igen (samtidighedsvagt)', async () => {
    const s = store()
    const { paste } = await s.put(stor)
    const første = await s.markSyncing(paste.localId)
    const anden = await s.markSyncing(paste.localId)
    expect(første?.state).toBe('syncing')
    expect(anden).toBeNull()
  })

  it('en paste markeret som afsendt forsvinder fra kladden men bevares som synced', async () => {
    const s = store()
    const { paste } = await s.put(stor, { draftKey: DRAFT })
    await s.markSyncing(paste.localId)
    await s.markSynced(paste.localId, { serverId: 'abc', reference: '[paste:abc +30 linjer]' })
    await s.markSent(paste.localId)
    expect(await s.listDraft(DRAFT)).toEqual([])
    expect((await s.getByServerId('abc'))?.text).toBe(stor)
  })

  it('«prøv igen» nulstiller en fejlet paste til local og forsøgstælleren til 0', async () => {
    const s = store()
    const { paste } = await s.put(stor)
    for (let i = 0; i < 3; i++) { await s.markSyncing(paste.localId); await s.markFailed(paste.localId, 'x') }
    expect((await s.get(paste.localId))?.attempts).toBe(3)
    const r = await s.resetForRetry(paste.localId)
    expect(r?.state).toBe('local')
    expect(r?.attempts).toBe(0)
    expect(r?.lastError).toBeNull()
    expect(await s.resetForRetry(paste.localId)).toBeNull() // kun failed kan nulstilles
  })

  it('genstart midt i sync: en «syncing» uden aktiv sync kan genoptages', async () => {
    const a = store()
    const { paste } = await a.put(stor, { draftKey: DRAFT })
    await a.markSyncing(paste.localId)
    // procesen døde: en ny instans ser «syncing», men ingen holder låsen
    const b = store()
    const genoptaget = await b.resumeInterrupted()
    expect(genoptaget.map((p) => p.localId)).toEqual([paste.localId])
    expect((await b.get(paste.localId))?.state).toBe('failed')
    expect((await b.get(paste.localId))?.lastError).toMatch(/afbrudt|interrupted/i)
    expect((await b.markSyncing(paste.localId))?.state).toBe('syncing')
  })
})

describe('oprydning: aldrig noget der ikke er bekræftet', () => {
  const DAG = 86_400_000

  it.each(['age', 'budget'])('retains uploaded but unsent draft through %s cleanup and reload', async (limit) => {
    let now = 1000
    const s = store({ now: () => now })
    const { paste } = await s.put(stor, { draftKey: DRAFT })
    await s.markSyncing(paste.localId)
    await s.markSynced(paste.localId, { serverId: 'draft', reference: '[paste:draft +30 linjer]' })
    now += 20 * DAG
    const limits = limit === 'age' ? { maxAgeMs: 14 * DAG } : { maxAgeMs: 365 * DAG, maxBytes: 0 }
    expect(await s.cleanup(limits)).toEqual({ removed: 0 })
    const restored = await store().listDraft(DRAFT)
    expect(restored).toHaveLength(1)
    expect(restored[0]?.text).toBe(stor)
    expect(restored[0]?.reference).toBe('[paste:draft +30 linjer]')
    // Only the actual message acknowledgement releases it into the evictable cache.
    await s.markSent(paste.localId)
    now += 20 * DAG
    expect(await s.cleanup(limits)).toEqual({ removed: 1 })
  })

  it('sletter kun synced pastes ældre end retentionen — aldrig local/syncing/failed, uanset alder', async () => {
    let nu = 1_000_000
    const s = store({ now: () => nu })
    const lokal = (await s.put('a\n'.repeat(30))).paste
    const syncing = (await s.put('b\n'.repeat(30))).paste
    const fejlet = (await s.put('c\n'.repeat(30))).paste
    const gammel = (await s.put('d\n'.repeat(30))).paste
    const frisk = (await s.put('e\n'.repeat(30))).paste
    await s.markSyncing(syncing.localId)
    await s.markSyncing(fejlet.localId); await s.markFailed(fejlet.localId, 'x')
    for (const p of [gammel, frisk]) {
      await s.markSyncing(p.localId)
      await s.markSynced(p.localId, { serverId: 's' + p.localId, reference: 'r' })
      await s.markSent(p.localId)
    }
    nu += 20 * DAG
    // «frisk» synces først nu:
    await s.touch(frisk.localId)
    const r = await s.cleanup({ maxAgeMs: 14 * DAG })
    expect(r.removed).toBe(1)
    expect(await s.get(gammel.localId)).toBeNull()
    for (const p of [lokal, syncing, fejlet, frisk]) expect(await s.get(p.localId)).not.toBeNull()
  })

  it('maxBytes: fjerner ældste synced først og stopper når det er under grænsen; rører ikke ubekræftede', async () => {
    let nu = 1000
    const s = store({ now: () => nu })
    const tekst = (c: string) => (c + '\n').repeat(30)
    const ubekraeftet = (await s.put(tekst('u'))).paste
    const ids: string[] = []
    for (const c of ['a', 'b', 'c']) {
      nu += 10
      const p = (await s.put(tekst(c))).paste
      await s.markSyncing(p.localId)
      await s.markSynced(p.localId, { serverId: 's' + c, reference: 'r' })
      await s.markSent(p.localId)
      ids.push(p.localId)
    }
    const stoerrelse = tekst('a').length
    const r = await s.cleanup({ maxAgeMs: 365 * DAG, maxBytes: stoerrelse * 2 + 1 })
    expect(r.removed).toBe(1)
    expect(await s.get(ids[0]!)).toBeNull() // ældste
    expect(await s.get(ids[1]!)).not.toBeNull()
    expect(await s.get(ubekraeftet.localId)).not.toBeNull()
  })
})

describe('observerbarhed uden at lække indhold', () => {
  it('ingen hændelse indeholder pastens tekst', async () => {
    const events: LocalPasteEvent[] = []
    const s = store()
    s.onEvent((e) => events.push(e))
    const sentinel = 'TOP-SECRET-' + 'y\n'.repeat(30)
    const { paste } = await s.put(sentinel)
    await s.markSyncing(paste.localId)
    await s.markFailed(paste.localId, 'HTTP 500')
    await s.remove(paste.localId)
    expect(events.length).toBeGreaterThan(0)
    expect(JSON.stringify(events)).not.toContain('TOP-SECRET')
  })
})
