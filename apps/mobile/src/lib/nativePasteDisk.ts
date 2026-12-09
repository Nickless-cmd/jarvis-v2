import { NativePasteStore, type PasteDisk } from './nativePasteStore'
import type { ApiConfig } from './types'
const stores = new Map<string, Promise<NativePasteStore>>()
const scopeFor = (c: ApiConfig) => c.localUserId ? JSON.stringify([c.apiBaseUrl.replace(/\/+$/, ''), c.localUserId]) : ''

/** SDK 56 AES-GCM; only a per-account key goes into SecureStore, never paste text. */
async function createDisk(scope: string): Promise<PasteDisk> {
  const crypto = require('expo-crypto') as typeof import('expo-crypto')
  const secure = require('expo-secure-store') as typeof import('expo-secure-store')
  const { Directory, File, Paths } = require('expo-file-system') as typeof import('expo-file-system')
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
    read: async () => file.exists ? new TextDecoder().decode(await crypto.aesDecryptAsync(crypto.AESSealedData.fromCombined(await file.text()), key, { additionalData: aad })) : null,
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
export async function purgeNativePastes(config: ApiConfig) {
  if (!scopeFor(config)) return
  const store = await nativePasteStore(config)
  try { await store.closeAndPurge() }
  finally { stores.delete(scopeFor(config)) }
}
