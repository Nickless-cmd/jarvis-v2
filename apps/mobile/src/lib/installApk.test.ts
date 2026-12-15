import { downloadAndInstall } from './installApk'

it('downloadAndInstall er en funktion (importerbar + mocks loader)', () => {
  expect(typeof downloadAndInstall).toBe('function')
})

it('kalder install-intent efter download', async () => {
  const fs = require('expo-file-system/legacy')
  fs.createDownloadResumable.mockImplementationOnce((_url: string, dest: string) => ({ downloadAsync: jest.fn(async () => ({ uri: dest, status: 200 })) }))
  const IntentLauncher = require('expo-intent-launcher')
  await downloadAndInstall(
    { apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '0.1.29', version_code: 30, notes: '', filename: 'a.apk' }
  )
  expect(IntentLauncher.startActivityAsync).toHaveBeenCalled()
})

it.each(['../secrets.apk', '/absolute.apk', 'sub/escape.apk', 'sub\\escape.apk', 'x\n.apk'])('rejects unsafe manifest filename %s before download', async (filename) => {
  const fs = require('expo-file-system/legacy')
  fs.createDownloadResumable.mockClear()
  await expect(downloadAndInstall({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '1', version_code: 1, notes: '', filename })).rejects.toThrow()
  expect(fs.createDownloadResumable).not.toHaveBeenCalled()
})

it('does not install an HTTP failure carrying a file URI', async () => {
  const fs = require('expo-file-system/legacy')
  const intent = require('expo-intent-launcher')
  intent.startActivityAsync.mockClear()
  fs.createDownloadResumable.mockReturnValueOnce({ downloadAsync: jest.fn(async () => ({ uri: 'file:///cache/error.apk', status: 403 })) })
  await expect(downloadAndInstall({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '1', version_code: 1, notes: '', filename: 'app.apk' })).rejects.toThrow()
  expect(intent.startActivityAsync).not.toHaveBeenCalled()
})

it('pins the secure update download to version and digest before intent', async () => {
  const { NativeModules, Platform } = require('react-native')
  const intent = require('expo-intent-launcher')
  const { downloadAndInstallPinned } = require('./installApk')
  const downloadVerified = jest.fn().mockResolvedValue('file:///cache/verified.apk')
  NativeModules.ProtectedMediaTransport = { downloadVerified }
  jest.replaceProperty(Platform, 'OS', 'android')
  intent.startActivityAsync.mockClear()
  await downloadAndInstallPinned({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '1', version_code: 7, notes: '', filename: 'app.apk', sha256: 'a'.repeat(64) })
  expect(downloadVerified).toHaveBeenCalledWith('https://api.srvlab.dk/',
    `https://api.srvlab.dk/mobile/download?version_code=7&sha256=${'a'.repeat(64)}`, 't', 200 * 1024 * 1024, '.apk', 'a'.repeat(64))
  expect(intent.startActivityAsync).toHaveBeenCalledTimes(1)
})

it('refuses missing pinned-update evidence before native transport or installation', async () => {
  const { NativeModules, Platform } = require('react-native')
  const intent = require('expo-intent-launcher')
  const { downloadAndInstallPinned } = require('./installApk')
  const downloadVerified = jest.fn()
  NativeModules.ProtectedMediaTransport = { downloadVerified }
  jest.replaceProperty(Platform, 'OS', 'android')
  intent.startActivityAsync.mockClear()
  await expect(downloadAndInstallPinned({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '1', version_code: 7, notes: '', filename: 'app.apk' })).rejects.toThrow()
  expect(downloadVerified).not.toHaveBeenCalled()
  expect(intent.startActivityAsync).not.toHaveBeenCalled()
})

it('discards a pinned update completed after logout', async () => {
  const { NativeModules, Platform } = require('react-native')
  const intent = require('expo-intent-launcher')
  const fs = require('expo-file-system/legacy')
  const { downloadAndInstallPinned } = require('./installApk')
  const { rydBeskyttedeMedier } = require('./protectedMediaCache')
  let release!: (path: string) => void
  NativeModules.ProtectedMediaTransport = { downloadVerified: jest.fn(() => new Promise((resolve) => { release = resolve })) }
  jest.replaceProperty(Platform, 'OS', 'android')
  intent.startActivityAsync.mockClear()
  fs.deleteAsync.mockClear()
  const pending = downloadAndInstallPinned({ apiBaseUrl: 'https://api.srvlab.dk/', authToken: 't' },
    { version: '1', version_code: 7, notes: '', filename: 'app.apk', sha256: 'a'.repeat(64) })
  await rydBeskyttedeMedier()
  release('file:///cache/late.apk')
  await expect(pending).rejects.toThrow()
  expect(intent.startActivityAsync).not.toHaveBeenCalled()
  expect(fs.deleteAsync).toHaveBeenCalledWith('file:///cache/late.apk', { idempotent: true })
})
