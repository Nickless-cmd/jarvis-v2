import type { useAudioRecorder } from 'expo-audio'
import { microphonePermission } from './microphonePermission'
import { forgetRecording, recordingDb, startCapture, stopCapture, trimInterruption } from './audioCapture'
import { BARGE_POLL_MS, createBargeDetector } from './voiceActivity'
import { forgetSpeech, playSpeech, prepareSpeech } from './speechPlayback'
import { synthesizeTtsToFile } from './voiceApi'
import { type VoiceProvider, providerTitle } from './voicePreferences'
import type { ApiConfig } from './types'

/** Same detector and native clipping as a live turn. The microphone file never leaves the device. */
export async function checkInterruption(
  config: ApiConfig, voice: VoiceProvider, recorder: ReturnType<typeof useAudioRecorder>,
  { signal }: AbortController, status: (text: string) => void,
) {
  const live = () => !signal.aborted
  let audio: string | null = null
  let recording = false
  let playback: ReturnType<typeof playSpeech> | undefined
  let detector: ReturnType<typeof createBargeDetector> | undefined
  let poll: ReturnType<typeof setInterval> | undefined
  let limit: ReturnType<typeof setTimeout> | undefined
  let stage = 'Giv Jarvis adgang til mikrofonen, og prøv igen.'
  const stop = () => {
    clearInterval(poll)
    clearTimeout(limit)
    playback?.cancel()
    detector?.stop()
  }
  signal.addEventListener('abort', stop)
  try {
    if (!(await microphonePermission()).granted || !live()) return stage
    stage = 'Stemmen kunne ikke hentes. Prøv igen.'
    status('Henter stemmen…')
    const file = await synthesizeTtsToFile(config,
      'Afbryd mig nu. Jeg fortsætter med at tale, indtil jeg hører din stemme. Du kan for eksempel spørge mig, hvad klokken er.',
      signal, voice)
    audio = file.uri
    if (!live()) return ''
    await prepareSpeech()
    stage = 'Mikrofonen kunne ikke starte. Prøv igen.'
    recording = await startCapture(recorder, live)
    if (!recording || !live()) return stage
    const began = Date.now()
    status(providerTitle(file.provider) + ' taler · sig »vent lige«')
    let onset: number | null = null
    let micLost = false
    stage = 'Kunne ikke afspille lyd. Prøv igen.'
    const clip = playback = playSpeech(audio)
    audio = null
    const watch = detector = createBargeDetector(clip.duck)
    poll = setInterval(() => {
      const db = recordingDb(recorder)
      if (db === null) { micLost = true; stop(); return }
      onset = watch.sample(db, Date.now())
      if (onset !== null) stop()
    }, BARGE_POLL_MS)
    limit = setTimeout(stop, 10500)
    const played = await clip.done
    stop()
    if (!live()) return ''
    if (micLost) return 'Mikrofonen blev afbrudt. Prøv igen.'
    if (onset === null) return played ? 'Ingen afbrydelse registreret. Prøv at tale, mens Jarvis taler.' : stage
    const elapsed = Math.max(0, Date.now() - onset)
    stage = 'Stemmen stoppede, men optagelsen kunne ikke klippes. Prøv igen.'
    recording = false
    const uri = await stopCapture(recorder, true)
    if (!uri || !live()) { forgetRecording(uri); return stage }
    const trimmed = await trimInterruption(uri, Math.max(0, onset - began - 220))
    forgetRecording(trimmed)
    return 'Afbrydelse registreret efter ' + elapsed + ' ms. Prøven er afsluttet.'
  } catch {
    return live() ? stage : ''
  } finally {
    signal.removeEventListener('abort', stop)
    stop()
    if (recording) await stopCapture(recorder)
    if (audio) forgetSpeech(audio)
  }
}
