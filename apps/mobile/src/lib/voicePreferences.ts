import { CryptoDigestAlgorithm, digestStringAsync } from 'expo-crypto'
import * as Store from 'expo-secure-store'
import type { ApiConfig } from './types'

export type VoiceProvider = 'auto' | 'elevenlabs' | 'openai'
export type Transcriber = VoiceProvider | 'local'
export type LiveProvider = 'jesper' | 'jarvis'
export type AudioChoices = { voice: VoiceProvider; input: Transcriber; live?: boolean; liveProvider?: LiveProvider; fullTools?: boolean }

export const defaultAudio: AudioChoices = { voice: 'auto', input: 'local' }
export function providerTitle(provider: string) {
  switch (provider) {
    case 'openai': return 'OpenAI'
    case 'elevenlabs': return 'ElevenLabs'
    case 'local': return 'Jarvis lokalt'
    case 'device': return 'Telefonens stemme'
    case 'auto': return 'Auto'
    default: return 'Ukendt'
  }
}

function provider(value: unknown): VoiceProvider {
  return value === 'openai' || value === 'elevenlabs' ? value : 'auto'
}

async function storageKey(config: ApiConfig) {
  return 'audio.' + await digestStringAsync(CryptoDigestAlgorithm.SHA256,
    JSON.stringify([config.apiBaseUrl, config.localUserId]))
}

// No credential or recordings are persisted here. Never opt a new account
// into external transcription based on another person's settings.
const values = new WeakMap<ApiConfig, Promise<AudioChoices>>()
export function audioChoices(config: ApiConfig): Promise<AudioChoices> {
  const cached = values.get(config)
  if (cached) return cached
  if (!config.localUserId) return Promise.resolve(defaultAudio)
  const read = storageKey(config).then(key => Store.getItemAsync(key)).then(raw => {
    const data = raw && JSON.parse(raw)
    const input: Transcriber = ['auto', 'openai', 'elevenlabs'].includes(data?.input)
      ? provider(data.input) : 'local'
    return { voice: provider(data?.voice), input,
      ...(data?.liveProvider === 'jarvis' || data?.liveProvider === 'jesper' ? { liveProvider:data.liveProvider as LiveProvider } : {}),
      ...(data?.live === true ? { live:true } : {}),
      ...(data?.fullTools === true ? { fullTools:true } : {}) }
  }).catch(() => defaultAudio)
  values.set(config, read)
  return read
}

export async function saveAudioChoices(config: ApiConfig, next: AudioChoices) {
  if (config.localUserId) await Store.setItemAsync(await storageKey(config), JSON.stringify(next))
  values.set(config, Promise.resolve(next))
}
