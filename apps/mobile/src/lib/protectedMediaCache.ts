import * as FileSystem from 'expo-file-system/legacy'
import { NativeModules, Platform } from 'react-native'
import type { ApiConfig } from './types'
import { downloadProtected } from './protectedTransport'

const PREFIX = 'jarvis-protected-media-'
let generation = 0

export function protectedMediaGeneration(): number { return generation }

/** Remove protected copies and invalidate downloads still in flight. */
export async function rydBeskyttedeMedier(): Promise<void> {
  generation += 1
  const native = NativeModules.ProtectedMediaTransport
  try {
    if (Platform.OS === 'android' && typeof native?.invalidateScope === 'function') await native.invalidateScope()
  } finally {
    if (FileSystem.cacheDirectory) {
      const entries = await FileSystem.readDirectoryAsync(FileSystem.cacheDirectory)
      await Promise.all(entries.filter((name) => name.startsWith(PREFIX) || name.startsWith('img-') || name.startsWith('vid-')).map((name) =>
        FileSystem.deleteAsync(`${FileSystem.cacheDirectory}${name}`, { idempotent: true })))
    }
  }
}

/** Each request is reauthorized through the native no-redirect transport. */
export async function hentBeskyttetMedie(config: ApiConfig, url: string, navn: string, _prefix = 'img-'): Promise<string> {
  const current = generation
  const path = await downloadProtected(config, url, 200 * 1024 * 1024, navn)
  if (current !== generation) {
    await FileSystem.deleteAsync(path, { idempotent: true }).catch(() => undefined)
    throw new Error('Hentning af beskyttet medie blev afvist')
  }
  return path
}
