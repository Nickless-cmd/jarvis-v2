import { NativeModules } from 'react-native'
import { setAudioModeAsync, type useAudioRecorder } from 'expo-audio'
import * as FileSystem from 'expo-file-system/legacy'

type Recorder = ReturnType<typeof useAudioRecorder>

// Androids MediaRecorder frigiver mikrofonen asynkront. Lad både diktering,
// tale og afbrydelseslytning vente på en igangværende native overgang.
// Tilladelser, optagelsens varighed og netværk holder aldrig køen.
let ready = Promise.resolve()
function transition<T>(action: () => Promise<T>): Promise<T> {
  const operation = ready.then(action)
  ready = operation.then(() => undefined, () => undefined)
  return operation
}

export function forgetRecording(uri: string | null) {
  if (uri?.startsWith('file://')) {
    void FileSystem.deleteAsync(uri, { idempotent: true }).catch(() => undefined)
  }
}

async function finish(recorder: Recorder, keep: boolean): Promise<string | null> {
  let uri: string | null = null
  try {
    uri = recorder.uri
    // Android kan afvise et ultrakort klip uden at afvise løftet.
    // I så fald mangler url i status, selv om recorder.uri stadig er sat.
    const result: unknown = await recorder.stop()
    if (keep && (!result || typeof result !== 'object' || ('url' in result && result.url))) {
      return recorder.uri || uri
    }
  } catch {
    // En afbrudt optagelse må aldrig sendes til transskription.
  }
  forgetRecording(uri)
  return null
}

export function stopCapture(recorder: Recorder, keep = false) {
  return transition(() => finish(recorder, keep))
}

export function startCapture(recorder: Recorder, wanted: () => boolean, monitor = false) {
  return transition(async () => {
    if (!wanted()) return false
    if (!monitor) {
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true, shouldRouteThroughEarpiece: false })
      if (!wanted()) return false
    }
    await recorder.prepareToRecordAsync()
    if (!wanted()) {
      await finish(recorder, false)
      return false
    }
    try {
      recorder.record()
      return true
    } catch (error) {
      await finish(recorder, false)
      throw error
    }
  })
}

/** null betyder at optagelsen er afbrudt. En manglende måler er blot tavs. */
export function recordingDb(recorder: Recorder): number | null {
  try {
    const status = recorder.getStatus?.()
    if (status?.isRecording === false) return null
    return status?.metering ?? -160
  } catch { return null }
}

/** Kun ytringen og en kort optakt må forlade telefonen. Ingen genvej med
 * hele monitorfilen ved en manglende eller fejlet native beskæring. */
export async function trimInterruption(uri: string, startMs: number): Promise<string> {
  try {
    if (!Number.isFinite(startMs) || startMs < 0) throw new Error('Ugyldig optagetid')
    const result: unknown = await NativeModules.VoiceClip.trim(uri, Math.floor(startMs))
    if (typeof result !== 'string' || !result.startsWith('file://') || result === uri) {
      throw new Error('Ugyldigt lydklip')
    }
    return result
  } finally { forgetRecording(uri) }
}
