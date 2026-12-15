import * as FileSystem from 'expo-file-system/legacy'
import * as IntentLauncher from 'expo-intent-launcher'
import * as Crypto from 'expo-crypto'
import { NativeModules, Platform } from 'react-native'
import { protectedUrl } from './protectedUrl'
import { protectedMediaGeneration } from './protectedMediaCache'
import type { ApiConfig } from './types'
import type { UpdateManifest } from './appUpdate'

const GRANT_READ_URI_PERMISSION = 1

/**
 * Henter APK'en fra /mobile/download (med auth-header, progress via onProgress)
 * og fyrer systemets install-intent. Kaster ved fejl (UI viser fejl-toast).
 *
 * Bruger den klassiske file-system-API fra expo-file-system/legacy (i SDK 56
 * er den nye File/Directory-API default i roden — download-resumable + content-URI
 * lever i /legacy).
 */
export async function downloadAndInstall(
  config: ApiConfig,
  manifest: UpdateManifest,
  onProgress?: (fraction: number) => void
): Promise<void> {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.apk$/i.test(manifest.filename) || manifest.filename.includes('..') || !FileSystem.cacheDirectory) {
    throw new Error('Ugyldigt opdateringsnavn')
  }
  const url = new URL('/mobile/download', config.apiBaseUrl).toString()
  const dest = `${FileSystem.cacheDirectory}jarvis-update-${Crypto.randomUUID()}.apk`
  const task = FileSystem.createDownloadResumable(
    url,
    dest,
    { headers: config.authToken ? { Authorization: `Bearer ${config.authToken}` } : {} },
    (p) => {
      if (onProgress && p.totalBytesExpectedToWrite > 0) {
        onProgress(p.totalBytesWritten / p.totalBytesExpectedToWrite)
      }
    }
  )
  const result = await task.downloadAsync()
  if (!result?.uri || result.status < 200 || result.status >= 300 || result.uri !== dest) {
    await FileSystem.deleteAsync(dest, { idempotent: true }).catch(() => undefined)
    throw new Error('download gav ingen gyldig fil')
  }
  const contentUri = await FileSystem.getContentUriAsync(result.uri)
  await IntentLauncher.startActivityAsync('android.intent.action.VIEW', {
    data: contentUri,
    flags: GRANT_READ_URI_PERMISSION,
    type: 'application/vnd.android.package-archive',
  })
}

/** Review-only pinned path; the native gate remains closed until lifecycle proof is complete. */
export async function downloadAndInstallPinned(config: ApiConfig, manifest: UpdateManifest): Promise<void> {
  const sha256 = manifest.sha256
  if (!Number.isSafeInteger(manifest.version_code) || manifest.version_code <= 0 || !sha256 || !/^[0-9a-f]{64}$/.test(sha256)) {
    throw new Error('Opdateringens versionsbevis mangler')
  }
  const url = new URL('/mobile/download', config.apiBaseUrl)
  url.searchParams.set('version_code', String(manifest.version_code))
  url.searchParams.set('sha256', sha256)
  const address = protectedUrl(config.apiBaseUrl, url.toString())
  const native = NativeModules.ProtectedMediaTransport
  if (Platform.OS !== 'android' || !config.authToken || typeof native?.downloadVerified !== 'function') {
    throw new Error('Sikker opdatering er ikke tilgængelig')
  }
  const generation = protectedMediaGeneration()
  const file: unknown = await native.downloadVerified(config.apiBaseUrl, address, config.authToken, 200 * 1024 * 1024, '.apk', sha256)
  if (typeof file !== 'string' || !file.startsWith('file://')) throw new Error('Opdateringen kunne ikke verificeres')
  if (generation !== protectedMediaGeneration()) {
    await FileSystem.deleteAsync(file, { idempotent: true }).catch(() => undefined)
    throw new Error('Opdateringen blev afvist')
  }
  const contentUri = await FileSystem.getContentUriAsync(file)
  if (generation !== protectedMediaGeneration()) {
    await FileSystem.deleteAsync(file, { idempotent: true }).catch(() => undefined)
    throw new Error('Opdateringen blev afvist')
  }
  await IntentLauncher.startActivityAsync('android.intent.action.VIEW', {
    data: contentUri, flags: GRANT_READ_URI_PERMISSION, type: 'application/vnd.android.package-archive',
  })
}
