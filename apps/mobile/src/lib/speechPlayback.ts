import { createAudioPlayer } from 'expo-audio'
import * as FileSystem from 'expo-file-system/legacy'

export function forgetSpeech(uri: string) {
  void FileSystem.deleteAsync(uri, { idempotent: true }).catch(() => undefined)
}

/** En afspilning ejer sin fil og skal afsluttes præcis én gang, også ved
 * Androids asynkrone dekoderfejl eller når brugeren afbryder midt i et svar. */
export function playSpeech(uri: string) {
  let player: ReturnType<typeof createAudioPlayer> | undefined
  let settle: (played: boolean) => void
  const done = new Promise<boolean>(resolve => { settle = resolve })
  let ended = false
  const finish = (played: boolean) => {
    if (ended) return
    ended = true
    clearTimeout(timer)
    try { player?.remove() } catch { /* frigivet */ }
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
      else if (s.playing) {
        clearTimeout(timer)
        timer = setTimeout(() => finish(false), 12000)
      }
    })
    player.play()
  } catch { finish(false) }
  return { done, cancel: () => finish(false) }
}
