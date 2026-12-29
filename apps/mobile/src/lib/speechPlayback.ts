import { createAudioPlayer, setAudioModeAsync } from 'expo-audio'
import * as FileSystem from 'expo-file-system/legacy'
import * as Speech from 'expo-speech'

export function forgetSpeech(uri: string) {
  void FileSystem.deleteAsync(uri, { idempotent: true }).catch(() => undefined)
}

// Behold headset/Bluetooth på systemets medierute. Lad samtalens mikrofon
// være i fred, når den lytter efter en afbrydelse.
export async function prepareSpeech() {
  try {
    await setAudioModeAsync({ playsInSilentMode: true, shouldRouteThroughEarpiece: false })
  } catch { /* Enheden kan stadig afspille med sin eksisterende lydrute. */ }
}

/** En afspilning ejer sin fil og skal afsluttes præcis én gang, også ved
 * Androids asynkrone dekoderfejl eller når brugeren afbryder midt i et svar. */
export function playSpeech(uri: string) {
  let player: ReturnType<typeof createAudioPlayer> | undefined
  let settle: (played: boolean) => void
  const done = new Promise<boolean>(resolve => { settle = resolve })
  let ended = false
  let position = 0
  let speakingVolume: number | null = null
  const duck = (quiet: boolean): boolean => {
    if (!player || ended) return false
    try {
      if (quiet && speakingVolume === null) {
        const volume = player.volume
        if (!Number.isFinite(volume) || volume <= 0) return false
        player.volume = volume * 0.1
        speakingVolume = volume
      } else if (!quiet && speakingVolume !== null) {
        player.volume = speakingVolume
        speakingVolume = null
      }
      return true
    } catch { return false }
  }
  const finish = (played: boolean) => {
    if (ended) return
    ended = true
    clearTimeout(timer)
    try { player?.pause() } catch { /* frigivet */ }
    // Expo Android remove() fjerner kun opslaget i AudioModule.players.
    // release() lukker også ExoPlayer og den tilhørende MediaSession.
    try { player?.remove() } catch { /* frigivet */ }
    try { player?.release() } catch { /* frigivet */ }
    player = undefined
    forgetSpeech(uri)
    settle(played)
  }
  let timer = setTimeout(() => finish(false), 12000)
  try {
    player = createAudioPlayer({ uri })
    player.addListener('playbackStatusUpdate', s => {
      if (ended) return
      if (s.didJustFinish) finish(true)
      else if (s.error || s.playbackState === 'error') finish(false)
      // En fastlåst dekoder kan blive ved at sende playing=true.
      else if (s.playing && s.currentTime > position) {
        position = s.currentTime
        clearTimeout(timer)
        timer = setTimeout(() => finish(false), 12000)
      }
    })
    if (!ended) player.play()
  } catch { finish(false) }
  return { done, duck, cancel: () => finish(false) }
}

// Androids stop gælder hele den lokale TTS-motor. Vent på et tidligere
// stop, så den gamle afbrydelse ikke rammer den nye replik.
let stopping = Promise.resolve()
export function speakDanish(text: string) {
  let ended = false
  let started = false
  let settle!: () => void
  const done = new Promise<void>(resolve => { settle = resolve })
  const finish = () => {
    if (ended) return
    ended = true
    clearTimeout(timer)
    settle()
  }
  const cancel = () => {
    if (ended) return
    if (started) {
      try { stopping = Speech.stop().catch(() => undefined) } catch { /* frigivet */ }
    }
    finish()
  }
  const timer = setTimeout(cancel, 12000 + text.length * 180)
  void stopping.then(() => {
    if (ended) return
    started = true
    try {
      Speech.speak(text, { language: 'da-DK', onDone: finish, onStopped: finish, onError: finish })
    } catch { finish() }
  })
  return { done, cancel }
}
