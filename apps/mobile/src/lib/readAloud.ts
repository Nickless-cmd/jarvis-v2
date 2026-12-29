import { playSpeech, forgetSpeech } from './speechPlayback'
import * as Speech from 'expo-speech'
import { synthesizeTtsToFile } from './voiceApi'
import { clampForSpeech, stripForSpeech } from './speechText'
import type { ApiConfig } from './types'

/**
 * Læs en besked op med JARVIS' EGEN stemme.
 *
 * To ting var galt før. Den læste beskedens RÅ markdown, så syntesen sagde
 * «stjerne stjerne» og stavede kodeblokke. Og den brugte telefonens indbyggede
 * stemme — så han lød som en oplæsningsmaskine og ikke som sig selv, selv om
 * ElevenLabs-kontoen har været aktiv hele tiden (stemmen hedder
 * «Mathias - Storyteller», verificeret 3. sept.).
 *
 * Telefonens stemme er stadig med som REDE, ikke som førstevalg: uden net eller
 * ved en fejl på serveren er en mekanisk oplæsning bedre end tavshed. Men den
 * får den rensede tekst, så den heller ikke citerer tegn.
 */

let cancel: (() => void) | undefined
let generation = 0

export function stopReading(): void {
  generation += 1
  cancel?.()
  cancel = undefined
  try { void Speech.stop().catch(() => undefined) } catch { /* frigivet */ }
}

export async function readAloud(
  config: ApiConfig | null,
  markdown: string,
  onDone: () => void
): Promise<'jarvis' | 'device' | 'none'> {
  const text = clampForSpeech(stripForSpeech(markdown))
  if (!text) { onDone(); return 'none' }

  stopReading()

  const id = generation
  const finish = () => {
    if (id !== generation) return
    generation += 1
    cancel = undefined
    onDone()
  }
  cancel = onDone
  const device = () => {
    try {
      Speech.speak(text, { language: 'da-DK', onDone: finish, onStopped: finish, onError: finish })
      return 'device' as const
    } catch {
      finish()
      return 'none' as const
    }
  }
  if (config?.authToken) {
    try {
      const { uri } = await synthesizeTtsToFile(config, text)
      if (id !== generation) { forgetSpeech(uri); return 'none' }
      const clip = playSpeech(uri)
      cancel = () => { clip.cancel(); onDone() }
      void clip.done.then(played => {
        if (id !== generation) return
        if (played) finish()
        else { cancel = onDone; device() }
      })
      return 'jarvis'
    } catch {
      if (id !== generation) return 'none'
    }
  }
  return device()
}
