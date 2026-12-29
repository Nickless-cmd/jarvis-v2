import { useEffect, useMemo, useRef, useState } from 'react'
import { playSpeech, forgetSpeech, prepareSpeech, speakDanish } from './speechPlayback'
import { speechParts } from './speechText'
import { synthesizeTtsToFile } from './voiceApi'
import type { ApiConfig } from './types'

export interface SpeechPlayer {
  enqueue: (text: string) => void
  finish: () => void
  stop: () => void
  duck: (quiet: boolean) => boolean
  speaking: boolean
  provider: string
}

type AudioFile = { uri: string; provider: string }
type Entry = { text: string; file?: Promise<AudioFile | null> }
let release: (() => void) | undefined

/** Oplæsning fra en besked og en live-samtale deler én lydkanal.
 * Hent højst én replik frem, også når teksten ankommer under afspilning. */
export function createSpeechQueue(
  config: ApiConfig | null | undefined,
  onDone: () => void,
  onProvider: (name: string) => void,
  onSpeaking: (playing: boolean) => void,
  onReplaced?: () => void,
) {
  const queue: Entry[] = []
  let current: AbortController | undefined
  let cancel: (() => void) | undefined
  let setVolume: ((quiet: boolean) => boolean) | undefined
  let ducked = false
  const duck = (quiet: boolean) => {
    ducked = quiet && Boolean(setVolume?.(true))
    if (!quiet) setVolume?.(false)
    return ducked
  }
  let deviceOnly = false
  let finished = false
  let notified = false
  let route: Promise<void> | undefined

  const stop = () => {
    if (release === replace) release = undefined
    setVolume = undefined
    ducked = false
    current?.abort()
    current = undefined
    cancel?.()
    cancel = undefined
    for (const entry of queue) {
      void entry.file?.then(file => { if (file) forgetSpeech(file.uri) })
    }
    queue.length = 0
    route = undefined
    deviceOnly = false
    finished = notified = false
    onProvider('')
    onSpeaking(false)
  }
  const replace = () => { stop(); onReplaced?.() }
  const notify = () => {
    if (finished && !notified && !current && !queue.length) {
      notified = true
      deviceOnly = false
      route = undefined
      if (release === replace) release = undefined
      onDone()
    }
  }
  const prepare = (entry: Entry, signal: AbortSignal) => {
    entry.file ??= config?.authToken && !deviceOnly
      ? synthesizeTtsToFile(config, entry.text, signal).catch(() => null)
      : Promise.resolve(null)
    return entry.file
  }
  const pump = async () => {
    if (current) {
      if (cancel && queue[0]) void prepare(queue[0], current.signal)
      return
    }
    if (release !== replace) release?.()
    release = replace
    const controller = new AbortController()
    const { signal } = controller
    current = controller
    route ??= prepareSpeech()
    onSpeaking(true)
    while (!signal.aborted && queue.length) {
      const entry = queue.shift()!
      const [file] = await Promise.all([prepare(entry, signal), route])
      if (signal.aborted) {
        if (file) forgetSpeech(file.uri)
        return
      }
      // Ved udfald: vent ikke en hel netværkstimeout for hver sætning.
      // Næste svar prøver igen med den valgte stemme.
      if (!file) deviceOnly = true
      if (queue[0]) void prepare(queue[0], signal)
      let played = false
      if (file) {
        const clip = playSpeech(file.uri)
        setVolume = clip.duck
        if (ducked) clip.duck(true)
        cancel = clip.cancel
        onProvider(file.provider)
        played = await clip.done
        if (!signal.aborted) setVolume = undefined
      }
      if (!played && !signal.aborted) {
        const clip = speakDanish(entry.text)
        cancel = clip.cancel
        onProvider('device')
        await clip.done
      }
      if (signal.aborted) return
      cancel = undefined
    }
    if (signal.aborted) return
    current = undefined
    onSpeaking(false)
    notify()
  }
  return {
    enqueue(text: string) {
      const parts = speechParts(text)
      if (!parts.length) return
      finished = notified = false
      for (const part of parts) queue.push({ text: part })
      void pump()
    },
    finish() { finished = true; notify() },
    duck,
    stop,
  }
}

export function useSpeechPlayer(config: ApiConfig | null | undefined, onDone: () => void): SpeechPlayer {
  const [speaking, setSpeaking] = useState(false)
  const [provider, setProvider] = useState('')
  const doneRef = useRef(onDone)
  doneRef.current = onDone
  const queue = useMemo(() => createSpeechQueue(config, () => doneRef.current(), setProvider, setSpeaking),
    [config?.apiBaseUrl, config?.authToken])
  useEffect(() => queue.stop, [queue])
  return useMemo(() => ({ ...queue, speaking, provider }), [queue, speaking, provider])
}
