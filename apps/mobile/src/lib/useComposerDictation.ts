import { microphonePermission } from './microphonePermission'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Animated } from 'react-native'
import {
  RecordingPresets,
  useAudioRecorder,
} from 'expo-audio'
import type { ApiConfig } from './types'
import { transcribeAudio } from './voiceApi'
import { startCapture, stopCapture, recordingDb, forgetRecording } from './audioCapture'
import { stopReading } from './readAloud'
import { levelFromDb } from './voiceActivity'

export type DictationState = 'idle' | 'starting' | 'recording' | 'transcribing' | 'error'

export function useComposerDictation(config: ApiConfig | null | undefined, scope?: string) {
  const [state, setState] = useState<DictationState>('idle')
  const [elapsedMs, setElapsedMs] = useState(0)
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [level] = useState(() => new Animated.Value(0))
  const recording = useRef(false)
  const starting = useRef(false)
  const upload = useRef<AbortController | null>(null)
  const startedAt = useRef(0)
  // Generation: bumpes ved annullering. En transskription der er i luften når
  // brugeren annullerer, må IKKE skrive sit resultat ind bagefter — den ville
  // ellers genoplive et svar brugeren netop afviste. (Samme klasse som et sent
  // STT-svar efter stop; her er cancel det der trækker tæppet væk.)
  const generation = useRef(0)
  const poll = useRef<ReturnType<typeof setInterval> | null>(null)
  const recorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    numberOfChannels: 1,
    isMeteringEnabled: true,
    android: { ...RecordingPresets.HIGH_QUALITY.android, audioSource: 'voice_recognition' },
  })

  const stopPoll = useCallback(() => {
    if (poll.current) clearInterval(poll.current)
    poll.current = null
    level.setValue(0)
  }, [level])

  const stopRef = useRef<() => Promise<void>>(async () => {})
  const start = useCallback(async () => {
    if (!config || recording.current || starting.current || state === 'transcribing') return
    const turn = ++generation.current
    starting.current = true
    stopReading()
    setState('starting')
    setText('')
    setError('')
    try {
      const permission = await microphonePermission()
      if (turn !== generation.current) return
      if (!permission.granted) {
        setError('Giv Jarvis mikrofonadgang i telefonens indstillinger.')
        setState('error')
        return
      }
      if (!await startCapture(recorder, () => turn === generation.current)) return
      if (turn !== generation.current) { void stopCapture(recorder); return }
      recording.current = true
      startedAt.current = Date.now()
      setElapsedMs(0)
      setState('recording')
      poll.current = setInterval(() => {
        const duration = Date.now() - startedAt.current
        // Uret viser kun sekunder. Undgå at tegne hele chatten ved hvert dB-udslag.
        const seconds = Math.floor(duration / 1000)
        setElapsedMs(previous => Math.floor(previous / 1000) === seconds ? previous : duration)
        const db = recordingDb(recorder)
        if (db == null) {
          recording.current = false
          stopPoll()
          void stopCapture(recorder)
          setError('Mikrofonen blev afbrudt. Prøv igen.')
          setState('error')
          return
        }
        if (duration >= 5 * 60_000) {
          void stopRef.current()
          return
        }
        level.setValue(levelFromDb(db))
      }, 120)
    } catch (cause) {
      if (turn !== generation.current) return
      recording.current = false
      stopPoll()
      setError(`Kunne ikke starte diktering (${(cause as Error)?.message || 'ukendt fejl'}).`)
      setState('error')
    } finally {
      if (turn === generation.current) starting.current = false
    }
  }, [config, level, recorder, state, stopPoll])

  const stop = useCallback(async () => {
    if (!recording.current || !config) return
    recording.current = false
    stopPoll()
    setState('transcribing')
    const minGeneration = generation.current
    try {
      const uri = await stopCapture(recorder, true)
      if (generation.current !== minGeneration) { forgetRecording(uri); return }
      if (!uri) throw new Error('mangler lydfil')
      upload.current = new AbortController()
      const result = await transcribeAudio(config, uri, upload.current).finally(() => forgetRecording(uri))
      // Annulleret (eller ny optagelse) mens vi ventede: resultatet er forældet.
      if (generation.current !== minGeneration) return
      if (result.status !== 'ok') throw new Error(result.error || 'transskription fejlede')
      const value = String(result.text || '').trim()
      if (!value) {
        setError('Jeg hørte ikke noget. Prøv at tale igen.')
        setState('error')
        return
      }
      setText(value)
      setState('idle')
    } catch (cause) {
      if (generation.current !== minGeneration) return
      setError(`Kunne ikke transskribere (${(cause as Error)?.message || 'ukendt fejl'}).`)
      setState('error')
    }
  }, [config, recorder, stopPoll])

  useEffect(() => { stopRef.current = stop }, [stop])

  const cancel = useCallback(async () => {
    const turn = ++generation.current
    starting.current = false
    upload.current?.abort()
    upload.current = null
    const wasRecording = recording.current
    recording.current = false
    stopPoll()
    if (wasRecording) await stopCapture(recorder)
    if (generation.current !== turn) return
    setText('')
    setError('')
    setElapsedMs(0)
    setState('idle')
  }, [recorder, stopPoll])

  const clearResult = useCallback(() => {
    setText('')
    setError('')
    setState((current) => current === 'error' ? 'idle' : current)
  }, [])

  const identity = [scope, config?.apiBaseUrl, config?.authToken] as const
  const previous = useRef(identity)
  useLayoutEffect(() => {
    if (identity.some((value, i) => value !== previous.current[i])) void cancel()
    previous.current = identity
  }, [scope, config?.apiBaseUrl, config?.authToken, cancel])

  useEffect(() => () => {
    generation.current += 1
    upload.current?.abort()
    stopPoll()
    if (recording.current) {
      recording.current = false
      void stopCapture(recorder)
    }
  }, [recorder, stopPoll])

  return {
    state, level, elapsedMs, text, error,
    start, stop, cancel,
    clearResult,
  }
}
