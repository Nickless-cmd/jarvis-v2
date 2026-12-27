import { mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { nativePasteStore, purgeNativePastes } from './nativePasteDisk'
let mockDirectory: string
const mockKeys = new Map<string, string>()
jest.mock('expo-secure-store', () => ({
  WHEN_UNLOCKED_THIS_DEVICE_ONLY: 1,
  getItemAsync: async (key: string) => mockKeys.get(key) ?? null,
  setItemAsync: async (key: string, value: string) => { mockKeys.set(key, value) },
  deleteItemAsync: async (key: string) => { mockKeys.delete(key) },
}))
jest.mock('expo-crypto', () => {
  const crypto = require('node:crypto')
  return {
    CryptoDigestAlgorithm: { SHA256: 'sha256' }, AESKeySize: { AES256: 256 }, randomUUID: crypto.randomUUID,
    digestStringAsync: async (_: unknown, value: string) => crypto.createHash('sha256').update(value).digest('hex'),
    AESEncryptionKey: {
      generate: async () => { const bytes = crypto.randomBytes(32); return { bytes, encoded: async () => bytes.toString('base64') } },
      import: async (value: string) => ({ bytes: Buffer.from(value, 'base64') }),
    },
    // Android's Expo module only accepts ByteArray for fromCombined.
    AESSealedData: { fromCombined: (value: Uint8Array) => {
      if (!(value instanceof Uint8Array)) throw new TypeError('Expected native ByteArray')
      return Buffer.from(value)
    } },
    aesEncryptAsync: async (value: Uint8Array, key: { bytes: Buffer }, options: { additionalData: Uint8Array }) => {
      const iv = crypto.randomBytes(12), cipher = crypto.createCipheriv('aes-256-gcm', key.bytes, iv)
      cipher.setAAD(options.additionalData)
      const encrypted = Buffer.concat([cipher.update(value), cipher.final()])
      return { combined: async () => Buffer.concat([iv, encrypted, cipher.getAuthTag()]).toString('base64') }
    },
    aesDecryptAsync: async (raw: Buffer, key: { bytes: Buffer }, options: { additionalData: Uint8Array }) => {
      const decipher = crypto.createDecipheriv('aes-256-gcm', key.bytes, raw.subarray(0, 12))
      decipher.setAAD(options.additionalData); decipher.setAuthTag(raw.subarray(-16))
      return Buffer.concat([decipher.update(raw.subarray(12, -16)), decipher.final()])
    },
  }
})
jest.mock('expo-file-system', () => {
  const fs = require('node:fs'), path = require('node:path')
  class File {
    uri: string
    constructor(...parts: Array<string | { uri: string }>) { this.uri = path.join(...parts.map(p => typeof p === 'string' ? p : p.uri)) }
    get exists() { return fs.existsSync(this.uri) }
    text() { return Promise.resolve(fs.readFileSync(this.uri, 'utf8')) }
    write(text: string) { fs.writeFileSync(this.uri, text) }
    async move(destination: File) { fs.renameSync(this.uri, destination.uri); this.uri = destination.uri }
    delete() { fs.rmSync(this.uri, { recursive: true, force: true }) }
  }
  class Directory extends File { create() { fs.mkdirSync(this.uri, { recursive: true }) } }
  return { File, Directory, Paths: { get document() { return mockDirectory } } }
})
beforeEach(() => { mockDirectory = mkdtempSync(join(tmpdir(), 'expo-paste-disk-')); mockKeys.clear() })
afterEach(() => { rmSync(mockDirectory, { recursive: true, force: true }) })
it('uses the production adapter with real AES/files and survives mutable File.move without deleting its destination', async () => {
  const config = { apiBaseUrl: 'https://example.test/', authToken: 'fixture', localUserId: 'native-disk-a' } // noqa: literal-credential — isolated fake test identity
  const store = await nativePasteStore(config)
  await store.add('draft', 'Sensitive æøå 🚀')
  await store.add('draft', 'Second')
  const scopeFolder = join(mockDirectory, 'paste-v1', readdirSync(join(mockDirectory, 'paste-v1'))[0]!)
  const cipher = readFileSync(join(scopeFolder, 'store.gcm'), 'utf8')
  expect(cipher).not.toContain('Sensitive')
  expect(mockKeys.size).toBe(1)
  expect(readdirSync(scopeFolder)).toEqual(['store.gcm'])
  expect(await store.draft('draft')).toHaveLength(2)
  // A warm store never executes the Android read path. Reopen without its in-memory snapshot.
  await jest.isolateModulesAsync(async () => {
    const fresh = require('./nativePasteDisk') as typeof import('./nativePasteDisk')
    const reopened = await fresh.nativePasteStore(config)
    expect((await reopened.draft('draft')).map(row => row.text)).toEqual(['Sensitive æøå 🚀', 'Second'])
    expect(readFileSync(join(scopeFolder, 'store.gcm'), 'utf8')).toBe(cipher)
  })
  await purgeNativePastes(config)
  expect(mockKeys.size).toBe(0)
  expect(readdirSync(join(mockDirectory, 'paste-v1'))).toEqual([])
  await expect(store.draft('draft')).rejects.toThrow('lukket')
})
it('separates same-user data on different servers and refuses missing authenticated identity', async () => {
  const a = { apiBaseUrl: 'https://a.test/', authToken: 'fixture', localUserId: 'native-disk-b' } // noqa: literal-credential — isolated fake test identity
  const b = { ...a, apiBaseUrl: 'https://b.test/' }
  await (await nativePasteStore(a)).add('draft', 'only A')
  expect(await (await nativePasteStore(b)).draft('draft')).toEqual([])
  await expect(nativePasteStore({ ...a, localUserId: undefined })).rejects.toThrow('Log ind')
  await purgeNativePastes(a); await purgeNativePastes(b)
})
