import { toByteArray } from 'base64-js'
import { NativePasteStore, type PasteDisk } from './nativePasteStore'
import type { ApiConfig } from './types'
const stores = new Map<string, Promise<NativePasteStore>>()
const scopeFor = (c: ApiConfig) => c.localUserId ? JSON.stringify([c.apiBaseUrl.replace(/\/+$/, ''), c.localUserId]) : ''

/** Shown wherever encrypted pastes cannot be stored, so the state is never silent. */
export const PASTE_STORAGE_UNAVAILABLE =
  'Sikker lagring er ikke tilgængelig i denne build. Indsat tekst bliver kun i skrivefeltet — den gemmes ikke og sendes ikke som fil.'

/**
 * Native modules are resolved at USE time so a build without them only disables the
 * encrypted paste store instead of taking the app down at startup. A successful
 * require is not proof the native module exists — the probe performs one real digest
 * before the store is declared usable. The requires stay literal: Metro resolves them
 * statically and a variable would break that.
 */
async function nativeModules(): Promise<{
  crypto: typeof import('expo-crypto')
  secure: typeof import('expo-secure-store')
  fs: typeof import('expo-file-system')
}> {
  let modules: {
    crypto: typeof import('expo-crypto')
    secure: typeof import('expo-secure-store')
    fs: typeof import('expo-file-system')
  }
  try {
    modules = {
      crypto: require('expo-crypto'),
      secure: require('expo-secure-store'),
      fs: require('expo-file-system'),
    }
  } catch {
    throw new Error(PASTE_STORAGE_UNAVAILABLE)
  }
  try {
    await modules.crypto.digestStringAsync(modules.crypto.CryptoDigestAlgorithm.SHA256, 'jarvis.paste.probe')
  } catch {
    throw new Error(PASTE_STORAGE_UNAVAILABLE)
  }
  return modules
}

/** SDK 56 AES-GCM; only a per-account key goes into SecureStore, never paste text. */
async function createDisk(scope: string): Promise<PasteDisk> {
  const { crypto, secure, fs } = await nativeModules()
  const { Directory, File, Paths } = fs
  const hash = (value: string) => crypto.digestStringAsync(crypto.CryptoDigestAlgorithm.SHA256, value)
  const scopeHash = await hash(scope), keyName = 'jarvis.mobile.paste.' + scopeHash
  const directory = new Directory(Paths.document, 'paste-v1', scopeHash)
  directory.create({ intermediates: true, idempotent: true })
  const file = new File(directory, 'store.gcm')
  let encoded = await secure.getItemAsync(keyName)
  if (!encoded && file.exists) throw new Error('Paste-lagerets nøgle mangler. Ingen tekst er overskrevet.')
  const key = encoded ? await crypto.AESEncryptionKey.import(encoded, 'base64') : await crypto.AESEncryptionKey.generate(crypto.AESKeySize.AES256)
  if (!encoded) { encoded = await key.encoded('base64'); await secure.setItemAsync(keyName, encoded, { keychainAccessible: secure.WHEN_UNLOCKED_THIS_DEVICE_ONLY }) }
  const aad = new TextEncoder().encode(scope)
  return {
    hash,
    read: async () => {
      if (!file.exists) return null
      // Version 1 stores combined data as base64. Expo's Android bridge
      // requires a ByteArray here, even though its JS type permits strings.
      const bytes = toByteArray(await file.text())
      const sealed = crypto.AESSealedData.fromCombined(bytes)
      return new TextDecoder().decode(await crypto.aesDecryptAsync(sealed, key, { additionalData: aad }))
    },
    write: async value => {
      const sealed = await crypto.aesEncryptAsync(new TextEncoder().encode(value), key, { additionalData: aad })
      const name = crypto.randomUUID() + '.tmp'
      const tmp = new File(directory, name)
      try { tmp.write(await sealed.combined('base64')); await tmp.move(file, { overwrite: true }) }
      finally { const leftover = new File(directory, name); if (leftover.exists) leftover.delete() }
    },
    clear: async () => { if (directory.exists) directory.delete(); await secure.deleteItemAsync(keyName) },
  }
}
export function nativePasteStore(config: ApiConfig): Promise<NativePasteStore> {
  const scope = scopeFor(config)
  if (!scope) return Promise.reject(new Error('Log ind online én gang for at aktivere det sikre paste-lager'))
  let store = stores.get(scope)
  if (!store) {
    store = createDisk(scope).then(disk => new NativePasteStore(scope, disk))
    stores.set(scope, store)
    void store.catch(() => { if (stores.get(scope) === store) stores.delete(scope) })
  }
  return store
}
/**
 * Never throws: a missing crypto module must not block sign-in or sign-out. Returns
 * `false` when encrypted data could not be removed, so the caller can surface it
 * instead of the retention happening silently.
 */
export async function purgeNativePastes(config: ApiConfig): Promise<boolean> {
  const scope = scopeFor(config)
  if (!scope) return true
  try {
    const store = await nativePasteStore(config)
    try { await store.closeAndPurge() }
    finally { stores.delete(scope) }
    return true
  } catch {
    stores.delete(scope)
    return false
  }
}
