import { NativeModules, Platform } from 'react-native'
import { downloadProtected } from './protectedTransport'

it('uses the Android no-redirect native transport for same-origin URLs', async () => {
  const download = jest.fn().mockResolvedValue('file:///cache/protected')
  NativeModules.ProtectedMediaTransport = { download }
  jest.replaceProperty(Platform, 'OS', 'android')
  await expect(downloadProtected({ apiBaseUrl: 'https://api.example/', authToken: 'test-token' }, '/attachments/media/a', 1024)).resolves.toBe('file:///cache/protected')
  expect(download).toHaveBeenCalledWith('https://api.example/', 'https://api.example/attachments/media/a', 'test-token', 1024, '.bin')
})

it('fails closed without native transport and rejects external URLs before calling it', async () => {
  const download = jest.fn()
  NativeModules.ProtectedMediaTransport = { download }
  jest.replaceProperty(Platform, 'OS', 'android')
  await expect(downloadProtected({ apiBaseUrl: 'https://api.example/', authToken: 'test-token' }, 'https://evil.example/x', 1024)).rejects.toThrow()
  expect(download).not.toHaveBeenCalled()
  NativeModules.ProtectedMediaTransport = undefined
  await expect(downloadProtected({ apiBaseUrl: 'https://api.example/', authToken: 'test-token' }, '/a', 1024)).rejects.toThrow()
})

it('passes only an allowlisted extension to native storage', async () => {
  const download = jest.fn().mockResolvedValue('file:///cache/x.jpg')
  NativeModules.ProtectedMediaTransport = { download }
  jest.replaceProperty(Platform, 'OS', 'android')
  const config = { apiBaseUrl: 'https://api.example/', authToken: 'test-token' }
  await downloadProtected(config, '/a', 1024, 'photo.JPG')
  expect(download).toHaveBeenLastCalledWith(config.apiBaseUrl, 'https://api.example/a', 'test-token', 1024, '.jpg')
  await downloadProtected(config, '/a', 1024, '../../unsafe.exe')
  expect(download).toHaveBeenLastCalledWith(config.apiBaseUrl, 'https://api.example/a', 'test-token', 1024, '.bin')
})
