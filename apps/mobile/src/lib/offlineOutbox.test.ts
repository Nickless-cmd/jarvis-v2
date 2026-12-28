import * as SecureStore from 'expo-secure-store'
import {
  clearOutbox,
  enqueueOutboxItem,
  flushOutbox,
  loadOutbox,
  markOutboxFailed,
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

beforeEach(() => {
  jest.clearAllMocks()
})

it('queues chat messages with enough context to replay them after reconnect', async () => {
  store.getItemAsync.mockResolvedValueOnce(null)

  const item = await enqueueOutboxItem({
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
    'jarvis.mobile.offlineOutbox',
    expect.stringContaining('"kind":"chat_message"')
  )
})

it('drops delivered items and records retry errors without losing the rest', async () => {
  store.getItemAsync.mockResolvedValueOnce(JSON.stringify([
    { id: 'o1', kind: 'chat_message', createdAt: '2026-09-06T08:00:00.000Z', attempts: 0, sessionId: 's1', text: 'a' },
    { id: 'o2', kind: 'approval_action', createdAt: '2026-09-06T08:01:00.000Z', attempts: 0, approvalId: 'p1', action: 'approve' }
  ]))
  await removeOutboxItem('o1')
  expect(store.setItemAsync).toHaveBeenLastCalledWith(
    'jarvis.mobile.offlineOutbox',
    expect.stringContaining('"id":"o2"')
  )

  store.getItemAsync.mockResolvedValueOnce(JSON.stringify([
    { id: 'o2', kind: 'approval_action', createdAt: '2026-09-06T08:01:00.000Z', attempts: 0, approvalId: 'p1', action: 'approve' }
  ]))
  await markOutboxFailed('o2', 'offline')
  const saved = JSON.parse(String(store.setItemAsync.mock.calls.at(-1)?.[1]))
  expect(saved[0].attempts).toBe(1)
  expect(saved[0].lastError).toBe('offline')
})

it('treats corrupt storage as an empty queue and can clear it', async () => {
  store.getItemAsync.mockResolvedValueOnce('not json')
  await expect(loadOutbox()).resolves.toEqual([])
  await clearOutbox()
  expect(store.deleteItemAsync).toHaveBeenCalledWith('jarvis.mobile.offlineOutbox')
})


describe('flushOutbox', () => {
  // Tilstandsfuld mock: SecureStore som rigtig noegle-vaerdi, saa flush kan
  // laese/skrive gentagne gange som paa telefonen.
  let lager: string | null
  beforeEach(() => {
    lager = null
    store.getItemAsync.mockImplementation(async () => lager)
    store.setItemAsync.mockImplementation(async (_k: string, v: string) => { lager = v })
    store.deleteItemAsync.mockImplementation(async () => { lager = null })
  })

  const besked = (text: string) => ({ kind: 'chat_message' as const, sessionId: 's1', text })

  it('leverer i raekkefoelge og fjerner foerst efter kvittering', async () => {
    await enqueueOutboxItem(besked('en'))
    await enqueueOutboxItem(besked('to'))
    const leveret: string[] = []
    const resultat = await flushOutbox(async (item: OutboxItem) => {
      if (item.kind === 'chat_message') leveret.push(item.text)
    })
    expect(leveret).toEqual(['en', 'to'])
    expect(resultat).toMatchObject({ leveret: 2, fejletId: null, tilbage: 0 })
    await expect(loadOutbox()).resolves.toEqual([])
  })

  it('stopper ved foerste fejl og lader resten staa i raekkefoelge', async () => {
    await enqueueOutboxItem(besked('en'))
    const anden = await enqueueOutboxItem(besked('to'))
    await enqueueOutboxItem(besked('tre'))
    const resultat = await flushOutbox(async (item: OutboxItem) => {
      if (item.id === anden.id) throw new Error('server nede')
    })
    expect(resultat.leveret).toBe(1)
    expect(resultat.fejletId).toBe(anden.id)
    const tilbage = await loadOutbox()
    expect(tilbage.map((i) => (i.kind === 'chat_message' ? i.text : i.kind))).toEqual(['to', 'tre'])
    expect(tilbage[0]?.attempts).toBe(1)
    expect(tilbage[0]?.lastError).toBe('server nede')
  })

  it('samtidige enqueue taber ingen besked', async () => {
    await Promise.all([
      enqueueOutboxItem(besked('a')),
      enqueueOutboxItem(besked('b')),
      enqueueOutboxItem(besked('c')),
    ])
    const items = await loadOutbox()
    expect(items.map((i) => (i.kind === 'chat_message' ? i.text : ''))).toEqual(['a', 'b', 'c'])
  })

  it('korrupte poster droppes i stedet for at blokere koeen', async () => {
    lager = JSON.stringify([
      { id: 'x1', kind: 'ukendt', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0 },
      { id: 'x2', kind: 'chat_message', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0 },
      { id: 'x3', kind: 'chat_message', createdAt: '2026-12-28T00:00:00.000Z', attempts: 0, sessionId: 's1', text: 'ok' },
    ])
    const items = await loadOutbox()
    expect(items.map((i) => i.id)).toEqual(['x3'])
  })
})
