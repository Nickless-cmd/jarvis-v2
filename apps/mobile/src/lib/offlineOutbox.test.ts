import * as SecureStore from 'expo-secure-store'
import {
  clearOutbox,
  enqueueOutboxItem,
  flushOutbox,
  loadOutbox,
  markOutboxFailed,
  outboxScope,
  removeOutboxItem,
  type OutboxItem
} from './offlineOutbox'

jest.mock('expo-secure-store', () => ({
  __esModule: true,
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined)
}))

const store = SecureStore as jest.Mocked<typeof SecureStore>
const SCOPE = outboxScope({ apiBaseUrl: 'https://a.test', localUserId: 'u1' })

beforeEach(() => {
  jest.clearAllMocks()
})

it('queues chat messages with enough context to replay them after reconnect', async () => {
  store.getItemAsync.mockResolvedValueOnce(null)

  const item = await enqueueOutboxItem(SCOPE, {
    kind: 'chat_message',
    sessionId: 's1',
    text: 'fortsæt',
    attachmentIds: ['a1'],
    controls: {
      model: 'deepseek-v4-flash',
      providerChoice: 'deepseek',
      mode: 'chat',
      thinkingMode: 'fast',
      approvalMode: 'ask',
      researchMode: true
    }
  })

  expect(item.id).toMatch(/^outbox-/)
  expect(item.attempts).toBe(0)
  expect(item).toMatchObject({ controls: { thinkingMode: 'fast', researchMode: true } })
  expect(store.setItemAsync).toHaveBeenCalledWith(
    expect.stringMatching(/^jarvis\.mobile\.offlineOutbox\./),
    expect.stringContaining('"kind":"chat_message"')
  )
})

it('drops delivered items and records retry errors without losing the rest', async () => {
  store.getItemAsync.mockResolvedValueOnce(JSON.stringify([
    { id: 'o1', kind: 'chat_message', createdAt: '2026-09-06T08:00:00.000Z', attempts: 0, sessionId: 's1', text: 'a' },
    { id: 'o2', kind: 'approval_action', createdAt: '2026-09-06T08:01:00.000Z', attempts: 0, approvalId: 'p1', action: 'approve' }
  ]))
  await removeOutboxItem(SCOPE, 'o1')
  expect(store.setItemAsync).toHaveBeenLastCalledWith(
    expect.stringMatching(/^jarvis\.mobile\.offlineOutbox\./),
    expect.stringContaining('"id":"o2"')
  )

  store.getItemAsync.mockResolvedValueOnce(JSON.stringify([
    { id: 'o2', kind: 'approval_action', createdAt: '2026-09-06T08:01:00.000Z', attempts: 0, approvalId: 'p1', action: 'approve' }
  ]))
  await markOutboxFailed(SCOPE, 'o2', 'offline')
  const saved = JSON.parse(String(store.setItemAsync.mock.calls.at(-1)?.[1]))
  expect(saved[0].attempts).toBe(1)
  expect(saved[0].lastError).toBe('offline')
})

it('korrupt JSON er fail-closed: karantaene, ingen levering, ingen overskrivning', async () => {
  store.getItemAsync.mockImplementation(async (k: string) => (k.endsWith('.karantaene') ? null : 'not json'))
  await expect(loadOutbox(SCOPE)).resolves.toEqual([])
  expect(store.setItemAsync).toHaveBeenCalledWith(
    expect.stringMatching(/\.karantaene$/), 'not json')
  await expect(enqueueOutboxItem(SCOPE, { kind: 'chat_message', sessionId: 's1', text: 'x' }))
    .rejects.toThrow('karantaene')
  await clearOutbox(SCOPE)
  expect(store.deleteItemAsync).toHaveBeenCalledWith(
    expect.stringMatching(/^jarvis\.mobile\.offlineOutbox\./))
})


describe('flushOutbox', () => {
  // Tilstandsfuld mock: SecureStore som rigtig noegle-vaerdi, saa flush kan
  // laese/skrive gentagne gange som paa telefonen.
  let lager: string | null
  let kort: Map<string, string>
  beforeEach(() => {
    lager = null
    kort = new Map()
    store.getItemAsync.mockImplementation(async (k: string) => kort.get(k) ?? null)
    store.setItemAsync.mockImplementation(async (k: string, v: string) => { kort.set(k, v); lager = v })
    store.deleteItemAsync.mockImplementation(async (k: string) => { kort.delete(k); lager = null })
  })

  const besked = (text: string) => ({ kind: 'chat_message' as const, sessionId: 's1', text })

  it('leverer i raekkefoelge og fjerner foerst efter kvittering', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    await enqueueOutboxItem(SCOPE, besked('to'))
    const leveret: string[] = []
    const resultat = await flushOutbox(SCOPE, async (item: OutboxItem) => {
      if (item.kind === 'chat_message') leveret.push(item.text)
    })
    expect(leveret).toEqual(['en', 'to'])
    expect(resultat).toMatchObject({ leveret: 2, fejletId: null, tilbage: 0 })
    await expect(loadOutbox(SCOPE)).resolves.toEqual([])
  })

  it('stopper ved foerste fejl og lader resten staa i raekkefoelge', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    const anden = await enqueueOutboxItem(SCOPE, besked('to'))
    await enqueueOutboxItem(SCOPE, besked('tre'))
    const resultat = await flushOutbox(SCOPE, async (item: OutboxItem) => {
      if (item.id === anden.id) throw new Error('server nede')
    })
    expect(resultat.leveret).toBe(1)
    expect(resultat.fejletId).toBe(anden.id)
    const tilbage = await loadOutbox(SCOPE)
    expect(tilbage.map((i) => (i.kind === 'chat_message' ? i.text : i.kind))).toEqual(['to', 'tre'])
    expect(tilbage[0]?.attempts).toBe(1)
    expect(tilbage[0]?.lastError).toBe('server nede')
  })

  it('samtidige enqueue taber ingen besked', async () => {
    await Promise.all([
      enqueueOutboxItem(SCOPE, besked('a')),
      enqueueOutboxItem(SCOPE, besked('b')),
      enqueueOutboxItem(SCOPE, besked('c')),
    ])
    const items = await loadOutbox(SCOPE)
    expect(items.map((i) => (i.kind === 'chat_message' ? i.text : ''))).toEqual(['a', 'b', 'c'])
  })

  it('blandet array er fail-closed: raat indhold bevares, intet tabes ved enqueue', async () => {
    await enqueueOutboxItem(SCOPE, besked('seed')); const noegle = [...kort.keys()][0] as string
    const raat = JSON.stringify([
      { id: 'x3', kind: 'chat_message', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0, sessionId: 's1', text: 'ok' },
      { id: 'x2', kind: 'chat_message', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0 },
    ])
    kort.set(noegle, raat)
    // Visning er tom, men det raa indhold staar urort + i karantaene.
    await expect(loadOutbox(SCOPE)).resolves.toEqual([])
    expect(kort.get(noegle)).toBe(raat)
    expect(kort.get(`${noegle}.karantaene`)).toBe(raat)
    // Enqueue maa ikke overskrive og tabe den ufuldstaendige post.
    await expect(enqueueOutboxItem(SCOPE, besked('ny'))).rejects.toThrow('karantaene')
    expect(kort.get(noegle)).toBe(raat)
    // Flush leverer intet fra en blandet koe.
    const leveret: string[] = []
    await expect(flushOutbox(SCOPE, async (item) => { leveret.push(item.id) })).rejects.toThrow('karantaene')
    expect(leveret).toEqual([])
    expect(kort.get(noegle)).toBe(raat)
  })

  it('sen kvittering efter kontoskift sletter ikke den gamle koes post', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    let afbrydt = false
    const resultat = await flushOutbox(SCOPE, async () => { afbrydt = true }, () => afbrydt)
    expect(resultat.tilbage).toBe(1)
    expect(resultat.leveret).toBe(0)
    expect(await loadOutbox(SCOPE)).toHaveLength(1)
    // Positiv kontrol: uden afbrydelse leveres og fjernes den (dedup-replay
    // paa serveren goer genleveringen sikker).
    const r2 = await flushOutbox(SCOPE, async () => undefined)
    expect(r2).toMatchObject({ leveret: 1, tilbage: 0 })
  })

  it('sen fejl efter kontoskift muterer ikke den gamle koe', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    let afbrydt = false
    const resultat = await flushOutbox(SCOPE, async () => { afbrydt = true; throw new Error('sen fejl') }, () => afbrydt)
    expect(resultat.tilbage).toBe(1)
    const items = await loadOutbox(SCOPE)
    expect(items[0]?.attempts).toBe(0)
    expect(items[0]?.lastError).toBeUndefined()
  })

  it('to samtidige flush leverer samme post kun een gang', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    const leveret: string[] = []
    const lever = async (item: OutboxItem) => {
      // Giv den anden flush tid til at laese samme koe, hvis den kunne.
      await new Promise((r) => setTimeout(r, 10))
      leveret.push(item.id)
    }
    const [a, b] = await Promise.all([flushOutbox(SCOPE, lever), flushOutbox(SCOPE, lever)])
    expect(leveret).toHaveLength(1)
    expect(a.leveret + b.leveret).toBe(1)
    await expect(loadOutbox(SCOPE)).resolves.toEqual([])
  })

  it('laesefejl under enqueue overskriver ikke den eksisterende koe', async () => {
    const foerste = await enqueueOutboxItem(SCOPE, besked('foerste'))
    const gemtFoer = lager
    store.getItemAsync.mockRejectedValueOnce(new Error('keystore utilgaengelig'))
    await expect(enqueueOutboxItem(SCOPE, besked('anden'))).rejects.toThrow('keystore')
    // Ingen skrivning skete: den oprindelige post staar urort.
    expect(lager).toBe(gemtFoer)
    const items = await loadOutbox(SCOPE)
    expect(items.map((i) => i.id)).toEqual([foerste.id])
    // Positiv kontrol efter genopretning: enqueue virker igen og bevarer begge.
    await enqueueOutboxItem(SCOPE, besked('anden'))
    expect((await loadOutbox(SCOPE)).map((i) => (i.kind === 'chat_message' ? i.text : '')))
      .toEqual(['foerste', 'anden'])
  })

  it('laesefejl under flush leverer intet og sletter intet', async () => {
    await enqueueOutboxItem(SCOPE, besked('en'))
    const gemtFoer = lager
    store.getItemAsync.mockRejectedValueOnce(new Error('keystore utilgaengelig'))
    const leveret: string[] = []
    await expect(flushOutbox(SCOPE, async (item) => { leveret.push(item.id) })).rejects.toThrow('keystore')
    expect(leveret).toEqual([])
    expect(lager).toBe(gemtFoer)
    // Positiv kontrol: naeste flush leverer posten een gang.
    const resultat = await flushOutbox(SCOPE, async (item) => { leveret.push(item.id) })
    expect(resultat.leveret).toBe(1)
    expect(leveret).toHaveLength(1)
  })

  it('konto-scope: anden konto ser og sender aldrig foerste kontos koe', async () => {
    const anden = outboxScope({ apiBaseUrl: 'https://a.test', localUserId: 'u2' })
    await enqueueOutboxItem(SCOPE, besked('privat'))
    await expect(loadOutbox(anden)).resolves.toEqual([])
    const leveret: string[] = []
    const r = await flushOutbox(anden, async (item) => { leveret.push(item.id) })
    expect(r.leveret).toBe(0)
    expect(leveret).toEqual([])
    expect((await loadOutbox(SCOPE))).toHaveLength(1)
    // Anden backend, samme bruger: ogsaa isoleret.
    const andenBackend = outboxScope({ apiBaseUrl: 'https://b.test', localUserId: 'u1' })
    await expect(loadOutbox(andenBackend)).resolves.toEqual([])
  })

  it('gammel uscopet koe gaar i karantaene og leveres aldrig', async () => {
    kort.set('jarvis.mobile.offlineOutbox', JSON.stringify([
      { id: 'g1', kind: 'chat_message', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0, sessionId: 's1', text: 'gammel' },
    ]))
    await expect(loadOutbox(SCOPE)).resolves.toEqual([])
    expect(kort.has('jarvis.mobile.offlineOutbox')).toBe(false)
    expect(kort.get('jarvis.mobile.offlineOutbox.karantaene')).toContain('gammel')
  })
})
