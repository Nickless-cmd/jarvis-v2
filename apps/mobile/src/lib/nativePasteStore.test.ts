import { createCipheriv, createDecipheriv, createHash, randomBytes } from 'node:crypto'
import { mkdtemp, readFile, writeFile, rename, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { NativePasteStore, largePaste, type PasteDisk } from './nativePasteStore'

let directory: string
beforeEach(async () => { directory = await mkdtemp(join(tmpdir(), 'native-paste-')) })
afterEach(async () => { await rm(directory, { recursive: true, force: true }) })
function disk(scope: string, key = randomBytes(32)): PasteDisk {
  const path = join(directory, 'store.gcm')
  return {
    hash: async text => createHash('sha256').update(text).digest('hex'),
    read: async () => {
      let raw: Buffer
      try { raw = await readFile(path) } catch (e) { if ((e as NodeJS.ErrnoException).code === 'ENOENT') return null; throw e }
      const decipher = createDecipheriv('aes-256-gcm', key, raw.subarray(0, 12)); decipher.setAAD(Buffer.from(scope)); decipher.setAuthTag(raw.subarray(12, 28))
      return Buffer.concat([decipher.update(raw.subarray(28)), decipher.final()]).toString('utf8')
    },
    write: async value => {
      const iv = randomBytes(12), cipher = createCipheriv('aes-256-gcm', key, iv); cipher.setAAD(Buffer.from(scope))
      const ciphertext = Buffer.concat([cipher.update(value), cipher.final()])
      await writeFile(path + '.tmp', Buffer.concat([iv, cipher.getAuthTag(), ciphertext]))
      await rename(path + '.tmp', path)
    },
    clear: async () => { await rm(path, { force: true }) },
  }
}
const text = 'Privat æøå 🚀\n'.repeat(25)
const receipt = { paste_id: 'server-id', reference: '[paste:server-id +25 linjer]' }
it('keeps threshold edges inline', () => {
  expect(largePaste('a'.repeat(2000))).toBe(false); expect(largePaste('a'.repeat(2001))).toBe(true)
  expect(largePaste(Array(20).fill('a').join('\n'))).toBe(false); expect(largePaste(Array(21).fill('a').join('\n'))).toBe(true)
})
it('persists unicode drafts encrypted across restart and resolves local hits without GET', async () => {
  const adapter = disk('account-a'), first = new NativePasteStore('account-a', adapter)
  await first.add('chat:one', text)
  expect((await readFile(join(directory, 'store.gcm'))).includes(Buffer.from('Privat'))).toBe(false)
  const restarted = new NativePasteStore('account-a', adapter)
  expect((await restarted.draft('chat:one'))[0]?.text).toBe(text)
  expect(await restarted.draft('code:one')).toEqual([])
  const post = jest.fn(async () => receipt)
  const result = await restarted.sync('chat:one', post)
  await restarted.sync('chat:one', post)
  expect(post).toHaveBeenCalledTimes(1)
  const get = jest.fn(async () => 'wrong')
  expect(await restarted.resolve('server-id', get)).toBe(text); expect(get).not.toHaveBeenCalled()
  await restarted.acknowledge('chat:one', result.ids)
  expect(await restarted.draft('chat:one')).toEqual([])
})
it('failed uploads and invalid receipts preserve the persisted draft for explicit retry', async () => {
  const adapter = disk('a'), store = new NativePasteStore('a', adapter)
  await store.add('draft', text)
  await expect(store.sync('draft', async () => { throw new Error('offline') })).rejects.toThrow('offline')
  await expect(store.sync('draft', async () => ({ ...receipt, reference: '[paste:other +25 linjer]' }))).rejects.toThrow('ugyldig')
  expect((await new NativePasteStore('a', adapter).draft('draft'))[0]?.text).toBe(text)
})
it('preserves duplicate insertion order but uploads identical content only once', async () => {
  const store = new NativePasteStore('a', disk('a'))
  await store.add('draft', text); await store.add('draft', text)
  const post = jest.fn(async () => receipt), result = await store.sync('draft', post)
  expect(result.references).toEqual([receipt.reference, receipt.reference]); expect(post).toHaveBeenCalledTimes(1)
  await store.remove('draft', 0); expect(await store.draft('draft')).toHaveLength(1)
})
it('does not replace the last durable snapshot when disk commit fails', async () => {
  const adapter = disk('a'), store = new NativePasteStore('a', adapter)
  await store.add('draft', text)
  adapter.write = async () => { throw new Error('disk full') }
  await expect(store.add('draft', 'next')).rejects.toThrow('disk full')
  expect(await store.draft('draft')).toHaveLength(1)
  expect(await new NativePasteStore('a', adapter).draft('draft')).toHaveLength(1)
})
it('refuses scope/key mismatch, modified ciphertext and unknown versions without overwriting', async () => {
  const key = randomBytes(32), adapter = disk('a', key), store = new NativePasteStore('a', adapter)
  await store.add('draft', text)
  await expect(new NativePasteStore('b', disk('b', key)).draft('draft')).rejects.toThrow()
  await expect(new NativePasteStore('a', disk('a')).draft('draft')).rejects.toThrow()
  const path = join(directory, 'store.gcm'), raw = await readFile(path); raw[raw.length - 1] = raw[raw.length - 1]! ^ 1; await writeFile(path, raw)
  await expect(new NativePasteStore('a', adapter).draft('draft')).rejects.toThrow()
  await adapter.write(JSON.stringify({ version: 2, scope: 'a', records: {}, drafts: {} }))
  await expect(new NativePasteStore('a', adapter).draft('draft')).rejects.toThrow('sikkert')
})
it('logout fences an in-flight upload and removes local ciphertext', async () => {
  const adapter = disk('a'), store = new NativePasteStore('a', adapter)
  await store.add('draft', text)
  let release!: () => void, entered!: () => void
  const started = new Promise<void>(r => { entered = r })
  const sync = store.sync('draft', async () => { entered(); await new Promise<void>(r => { release = r }); return receipt })
  await started
  const closed = store.closeAndPurge(); release()
  await expect(sync).rejects.toThrow('lukket'); await closed
  await expect(store.draft('draft')).rejects.toThrow('lukket')
  expect(await adapter.read()).toBeNull()
})
it('keeps pending content past retention while pruning unreferenced old content', async () => {
  let now = 0
  const store = new NativePasteStore('a', disk('a'), () => now)
  await store.add('old', text)
  now = 31 * 86400_000
  await store.add('new', 'fresh')
  expect((await store.draft('old'))[0]?.text).toBe(text)
  await store.remove('old', 0)
  const get = jest.fn(async () => 'fetched')
  expect(await store.resolve('unknown', get)).toBe('fetched'); expect(get).toHaveBeenCalledTimes(1)
})
it('counts trailing newline like the server and blocks unconfirmed retries across process restart', async () => {
  expect(largePaste('a\n'.repeat(20))).toBe(false)
  const adapter = disk('a'), first = new NativePasteStore('a', adapter)
  await first.add('draft', text, { prefix: 'start ', suffix: ' end' })
  const result = await first.sync('draft', async () => receipt)
  expect(result.message).toBe('start [paste:server-id +25 linjer] end')
  await first.beginDelivery('draft')
  const fresh = new NativePasteStore('a', adapter), post = jest.fn(async () => receipt)
  await expect(fresh.sync('draft', post)).rejects.toThrow('Kontrollér')
  expect(post).not.toHaveBeenCalled()
  await fresh.allowRetry('draft')
  expect((await fresh.sync('draft', post)).message).toBe(result.message)
  expect(post).not.toHaveBeenCalled()
})
it('refuses ambiguous compact markers instead of inserting the wrong text', async () => {
  const adapter = disk('a'); let serial = 0
  adapter.hash = async () => 'a'.repeat(12) + (++serial).toString().padStart(52, '0')
  const store = new NativePasteStore('a', adapter)
  await store.add('draft', 'first')
  await expect(store.add('draft', 'second')).rejects.toThrow('tvetydig')
  expect((await store.draft('draft')).map(row => row.text)).toEqual(['first'])
})

it('flytter kladden ved første billede uden at overskrive en anden samtale', async () => {
  const device = disk('account')
  const store = new NativePasteStore('account', device)
  await store.add('_new', 'x'.repeat(2400), { prefix: 'Læs ', suffix: ' og se foto' })
  const before = await store.text('_new')
  await store.moveDraft('_new', 'new-id')
  const reopened = new NativePasteStore('account', device)
  expect(await reopened.text('_new')).toBe('')
  expect(await reopened.draft('_new')).toHaveLength(0)
  expect(await reopened.text('new-id')).toBe(before)
  expect(await reopened.draft('new-id')).toHaveLength(1)
  await reopened.edit('_new', 'anden besked')
  await expect(reopened.moveDraft('_new', 'new-id')).rejects.toThrow()
  expect(await reopened.text('_new')).toBe('anden besked')
})
