import { microphonePermission } from './microphonePermission'
import { type useAudioRecorder } from 'expo-audio'
import { File } from 'expo-file-system'
import type { ApiConfig } from './types'
import { startCapture, stopCapture, forgetRecording } from './audioCapture'
import { forgetSpeech, playSpeech, prepareSpeech } from './speechPlayback'
import { synthesizeTtsToFile, transcribeAudio } from './voiceApi'
import { type AudioChoices, providerTitle } from './voicePreferences'

type Recorder = ReturnType<typeof useAudioRecorder>

// Run a round-trip without sending anything to a conversation. In file mode
// the only input is the synthetic phrase. A physical test is always explicit.
export async function checkAudio(
  config: ApiConfig, choices: AudioChoices, code: boolean, recorder: Recorder | null,
  controller: AbortController, status: (text: string) => void,
) {
  const { signal } = controller
  const live = () => !signal.aborted
  let recording = false
  let audio: string | null = null
  let input: string | null = null
  let playback: ReturnType<typeof playSpeech> | undefined
  let stage = 'Kunne ikke hente stemmen. Prøv igen eller vælg en anden stemme.'
  const stop = () => {
    playback?.cancel()
    if (recorder && recording) {
      recording = false
      void stopCapture(recorder)
    }
  }
  signal.addEventListener('abort', stop)
  try {
    if (recorder) {
      stage = 'Giv Jarvis adgang til mikrofonen for at teste den.'
      if (!(await microphonePermission()).granted || !live()) return stage
    }
    const phrase = code ? 'Jarvis tester lyden i Code. Solen skinner i dag.' :
      'Jarvis tester lyden i chatten. Solen skinner i dag.'
    stage = 'Kunne ikke hente stemmen. Prøv igen eller vælg en anden stemme.'
    status('Henter stemmen…')
    const file = await synthesizeTtsToFile(config, phrase, signal, choices.voice)
    audio = file.uri
    if (!live()) return ''
    const voice = providerTitle(file.provider)
    await prepareSpeech()
    if (!live()) return ''
    if (recorder) {
      stage = 'Mikrofonen kunne ikke starte. Luk andre optagelser og prøv igen.'
      recording = await startCapture(recorder, live)
      if (!recording || !live()) return stage
      status('Mikrofonen lytter til ' + voice + '…')
      await new Promise(resolve => setTimeout(resolve, 220))
    } else {
      // Playback deletes its own file on completion.
      input = audio.replace(/\.mp3$/, '_probe.mp3')
      new File(audio).copy(new File(input))
      status('Afspiller med ' + voice + '…')
    }
    if (!live()) return ''
    stage = 'Kunne ikke afspille lyd. Kontrollér medielyd og headset.'
    playback = playSpeech(audio)
    audio = null
    const limit = setTimeout(stop, 8000)
    const played = await playback.done.finally(() => clearTimeout(limit))
    if (!played || !live()) return stage
    if (recorder) {
      await new Promise(resolve => setTimeout(resolve, 350))
      if (!live()) return ''
      recording = false
      input = await stopCapture(recorder, live())
    }
    if (!input || !live()) return 'Ingen optagelse. Prøv igen.'
    status(voice + ' afspillet · genkender dansk…')
    stage = 'Lyden blev afspillet, men talegenkendelsen svarede ikke. Prøv igen.'
    const transcript = await transcribeAudio(config, input, controller, choices.input)
    if (transcript.status !== 'ok') return stage
    const source = providerTitle(transcript.provider ?? 'local')
    const match = /sol(en)?\s+skinner/i.test(transcript.text)
    if (!match) return recorder
      ? 'Prøven blev ikke genkendt. Skru op for medielyd eller frakobl headset.'
      : 'Prøven blev ikke genkendt. Prøv en anden talegenkendelse.'
    return (recorder ? 'Mikrofon og lyd virker' : 'Lydprøven lykkedes') +
      ' · ' + voice + ' talte · ' + source + ' genkendte dansk'
  } catch {
    return live() ? stage : ''
  } finally {
    signal.removeEventListener('abort', stop)
    if (recording && recorder) await stopCapture(recorder)
    if (input) forgetRecording(input)
    if (audio) forgetSpeech(audio)
  }
}
