import * as FileSystem from 'expo-file-system/legacy'
import { File, UploadType } from 'expo-file-system'
import type { ApiConfig } from './types'

import { audioChoices, type Transcriber, type VoiceProvider } from './voicePreferences'

export type Transcript = { status: string; text: string; error?: string; provider?: string }

/** Send optaget lyd (fil-uri fra optageren) → /transcribe → tekst.
 *
 *  UPLOADET SKER NATIVT, ikke gennem fetch. Den oplagte RN-genvej —
 *  `form.append('file', { uri, name, type })` — er død under Expos fetch:
 *  den serialiserer multipart i JavaScript og kan ikke læse en fil-uri.
 *  Expo skriver det selv i convertFormData.ts: «uri is not supported for
 *  React Native's FormData». Resultatet var «Unsupported FormDataPart
 *  implementation» — kastet FØR noget som helst forlod telefonen, så
 *  serveren så aldrig et kald og der var intet at fejlsøge i logs.
 *
 *  File.upload() lader den native side bygge multipart-kroppen direkte fra
 *  filen. Den er ikke bare en omvej udenom fejlen: lyden passerer aldrig
 *  gennem JS-heapen, så en lang ytring koster ikke en base64-kopi i
 *  hukommelsen.
 *
 *  Filnavnet betyder noget i den anden ende: serveren vælger demuxer ud fra
 *  endelsen (.m4a), så en optagelse uden endelse ville blive gættet som webm.
 */
export async function transcribeAudio(
  config: ApiConfig,
  fileUri: string,
  controller = new AbortController(),
  selected?: Transcriber,
): Promise<Transcript> {
  const provider = selected ?? (await audioChoices(config)).input
  if (controller.signal.aborted) throw new Error('Afbrudt')
  const url = new URL('/transcribe', config.apiBaseUrl).toString()
  const timer = setTimeout(() => controller.abort(), provider === 'auto' ? 110000 : provider === 'local' ? 90000 : 45000)
  try {
    const res = await new File(fileUri).upload(url, {
      signal: controller.signal,
      uploadType: UploadType.MULTIPART,
      fieldName: 'file',
      mimeType: /\.mp3$/i.test(fileUri) ? 'audio/mpeg' : 'audio/m4a',
      parameters: provider === 'local' ? { language: 'da' } : { language: 'da', provider },
      headers: { Authorization: `Bearer ${config.authToken}` },
    })
    if (controller.signal.aborted) throw new Error('Afbrudt')
    if (res.status < 200 || res.status >= 300) throw new Error(`transcribe HTTP ${res.status}`)
    try {
      const result = JSON.parse(res.body)
      if (!result || typeof result.status !== 'string' || typeof result.text !== 'string') throw Error()
      return result as Transcript
    } catch {
      throw new Error('transcribe: uventet svar fra serveren')
    }
  } finally { clearTimeout(timer) }
}

let sequence = 0

/** Only Jarvis has the provider keys. Write MP3 bytes without constructing
 * a large base64 string on the same thread that handles taps and speech. */
export async function synthesizeTtsToFile(
  config: ApiConfig,
  text: string,
  signal?: AbortSignal,
  selected?: VoiceProvider,
): Promise<{ uri: string; provider: string }> {
  const voice = selected ?? (await audioChoices(config)).voice
  const url = new URL('/api/tts/synthesize', config.apiBaseUrl).toString()
  if (signal?.aborted) throw new Error('Afbrudt')
  const controller = new AbortController()
  const stop = () => controller.abort()
  signal?.addEventListener('abort', stop)
  const timer = setTimeout(stop, 20000)
  try {
    const res = await fetch(url, {
      signal: controller.signal,
      method: 'POST',
      headers: { Authorization: `Bearer ${config.authToken}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, provider: voice, openai_fallback: voice === 'auto' }),
    })
    if (!res.ok) throw new Error(`tts HTTP ${res.status}`)
    const provider = res.headers.get('X-TTS-Provider') || 'unknown'
    if (voice !== 'auto' && provider !== voice) throw new Error('Den valgte stemme er ikke tilgængelig')
    const buf = new Uint8Array(await res.arrayBuffer())
    if (controller.signal.aborted) throw new Error('Afbrudt')
    if (!buf.length) throw new Error('Tom lydfil')
    if (!FileSystem.cacheDirectory) throw new Error('Mangler lydlager')
    const uri = `${FileSystem.cacheDirectory}jarvis_tts_${Date.now()}_${++sequence}.mp3`
    const file = new File(uri)
    try { file.write(buf) } catch (error) {
      try { file.delete() } catch { /* No partial file. */ }
      throw error
    }
    return { uri, provider }
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', stop)
  }
}
