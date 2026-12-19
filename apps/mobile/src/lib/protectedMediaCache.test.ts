import * as FileSystem from 'expo-file-system/legacy'
import { hentBeskyttetMedie, rydBeskyttedeMedier } from './protectedMediaCache'
import { NativeModules, Platform } from 'react-native'

const download = jest.fn()

jest.mock('expo-crypto', () => {
  const crypto = jest.requireActual('crypto')
  return { CryptoDigestAlgorithm: { SHA256: 'sha256' },
    digestStringAsync: async (_: string, value: string) => crypto.createHash('sha256').update(value).digest('hex') }
})

const fs = FileSystem as jest.Mocked<typeof FileSystem>
const a = { apiBaseUrl: 'https://example.test/', authToken: 'account-a' }
const b = { apiBaseUrl: 'https://example.test/', authToken: 'account-b' }

beforeEach(() => {
  jest.clearAllMocks()
  jest.replaceProperty(Platform, 'OS', 'android')
  NativeModules.ProtectedMediaTransport = { download }
  fs.getInfoAsync.mockResolvedValue({ exists: true, size: 99 } as never)
  fs.makeDirectoryAsync.mockResolvedValue(undefined)
  fs.deleteAsync.mockResolvedValue(undefined)
  fs.readDirectoryAsync.mockResolvedValue([])
})

it('revalidates even with a cached file and rejects a revoked credential', async () => {
  download.mockRejectedValue(new Error('revoked'))
  await expect(hentBeskyttetMedie(a, '/attachments/image/one', 'same.png')).rejects.toThrow()
  expect(download).toHaveBeenCalledTimes(1)
})

it('scopes files by account and full URL even with identical names', async () => {
  download.mockResolvedValueOnce('file:///cache/one').mockResolvedValueOnce('file:///cache/two').mockResolvedValueOnce('file:///cache/three')
  const first = await hentBeskyttetMedie(a, '/attachments/image/one', 'same.png')
  const second = await hentBeskyttetMedie(b, '/attachments/image/one', 'same.png')
  const third = await hentBeskyttetMedie(a, '/attachments/image/two', 'same.png')
  expect(new Set([first, second, third]).size).toBe(3)
  expect(first).not.toContain('account-a')
  expect(download.mock.calls.map((call) => [call[1], call[2]])).toEqual([
    ['https://example.test/attachments/image/one', 'account-a'],
    ['https://example.test/attachments/image/one', 'account-b'],
    ['https://example.test/attachments/image/two', 'account-a'],
  ])
})

it('purges protected-media directories on signout', async () => {
  fs.readDirectoryAsync.mockResolvedValue(['jarvis-protected-media-a', 'img-legacy', 'vid-legacy', 'other'])
  await rydBeskyttedeMedier()
  expect(fs.deleteAsync).toHaveBeenCalledTimes(3)
  expect(fs.deleteAsync.mock.calls[0]?.[0]).toContain('jarvis-protected-media-a')
})

it('does not return an in-flight download after logout cleanup', async () => {
  let release!: () => void
  let started!: () => void
  const ready = new Promise<void>((resolve) => { started = resolve })
  download.mockImplementation(async () => { started(); await new Promise<void>((resolve) => { release = resolve }); return 'file:///cache/late' })
  const pending = hentBeskyttetMedie(a, '/attachments/image/one', 'same.png')
  await ready
  await rydBeskyttedeMedier()
  release()
  await expect(pending).rejects.toThrow()
  expect(fs.deleteAsync).toHaveBeenCalledWith('file:///cache/late', { idempotent: true })
})

it.each(['https://evil.example/steal', '//evil.example/steal', 'https://example.test.evil.example/a', 'https://user:pass@example.test/a'])('never sends bearer to an unsafe media address %s', async (url) => {
  await expect(hentBeskyttetMedie(a, url, 'private.png')).rejects.toThrow()
  expect(download).not.toHaveBeenCalled()
})

it('invalidates native work before deleting cached copies at logout', async () => {
  const invalidateScope = jest.fn(async () => undefined)
  NativeModules.ProtectedMediaTransport = { download, invalidateScope }
  await rydBeskyttedeMedier()
  expect(invalidateScope).toHaveBeenCalledTimes(1)
  expect(invalidateScope.mock.invocationCallOrder[0]).toBeLessThan(fs.readDirectoryAsync.mock.invocationCallOrder[0]!)
})

it('still deletes cached copies when native invalidation fails and reports the failure', async () => {
  NativeModules.ProtectedMediaTransport = { download, invalidateScope: jest.fn().mockRejectedValue(new Error('unavailable')) }
  fs.readDirectoryAsync.mockResolvedValue(['jarvis-protected-media-native'])
  await expect(rydBeskyttedeMedier()).rejects.toThrow()
  expect(fs.deleteAsync).toHaveBeenCalledWith('file:///cache/jarvis-protected-media-native', { idempotent: true })
})
