import { NativeModules, Platform } from 'react-native'
import type { ApiConfig } from './types'
import { protectedUrl } from './protectedUrl'

/** Android native implementation rejects redirects; other runtimes fail closed. */
export async function downloadProtected(config: ApiConfig, value: string, maxBytes: number, filename = ''): Promise<string> {
  const address = protectedUrl(config.apiBaseUrl, value)
  const native = NativeModules.ProtectedMediaTransport
  if (Platform.OS !== 'android' || !config.authToken || typeof native?.download !== 'function') {
    throw new Error('Beskyttet filtransport er ikke tilgængelig')
  }
  const extension = filename.match(/\.(png|jpe?g|gif|webp|avif|mp4|webm|pdf)$/i)?.[0].toLowerCase() ?? '.bin'
  const uri: unknown = await native.download(config.apiBaseUrl, address, config.authToken, maxBytes, extension)
  if (typeof uri !== 'string' || !uri.startsWith('file://')) throw new Error('Beskyttet fil kunne ikke hentes sikkert')
  return uri
}
