import { useCallback, useEffect, useRef, useState } from 'react'
import { playSpeech, forgetSpeech } from './speechPlayback'
import * as Speech from 'expo-speech'
import { clampForSpeech, stripForSpeech } from './speechText'
import { synthesizeTtsToFile } from './voiceApi'
import type { ApiConfig } from './types'

/**
 * En kø af replikker der siges i rækkefølge, mens svaret stadig skrives.
 *
 * Køen findes for at holde ÉN ting adskilt: hvad der bliver sagt hvornår.
 * Samtale-tilstandsmaskinen skal kunne aflevere en sætning og gå videre uden at
 * vide om der stadig spilles noget, og uden at risikere at to stykker spiller
 * oven i hinanden.
 *
 * Næste stykke bliver syntetiseret MENS det forrige spiller. Uden det ville der
 * være et hul ved hver sætningsgrænse på størrelse med en netværkstur, og en
 * oplæsning med huller i lyder værre end en der bare kommer sent.
 */

export interface SpeechPlayer {
  /** Læg en replik i køen. Tom tekst ignoreres. */
  enqueue: (text: string) => void
  /** Der kommer ikke mere. Når køen er tom, meldes der færdig. */
  finish: () => void
  /** Stop alt NU og smid resten væk — bruges når han bliver afbrudt. */
  stop: () => void
  speaking: boolean
  provider: string
}

export function useSpeechPlayer(
  config: ApiConfig | null | undefined,
  onDone: () => void,
): SpeechPlayer {
  const [speaking, setSpeaking] = useState(false)
  const [provider, setProvider] = useState('')

  const queue = useRef<string[]>([])
  const busy = useRef(false)
  const noMore = useRef(false)
  const cancel = useRef<(() => void) | null>(null)
  // Stiger ved hver stop(). En syntese der var undervejs da han afbrød, må
  // ikke nå at spille bagefter — den tjekker sit eget nummer før den spiller.
  const epoch = useRef(0)
  const doneRef = useRef(onDone)
  useEffect(() => { doneRef.current = onDone }, [onDone])

  const speakNative = useCallback(async (text: string) => {
    setProvider('device')
    await new Promise<void>((resolve) => {
      cancel.current = resolve
      try { Speech.speak(text, { language: 'da-DK', onDone: resolve, onStopped: resolve, onError: () => resolve() }) }
      catch { resolve() }
    })
  }, [])

  const pump = useCallback(async () => {
    if (busy.current) return
    busy.current = true
    const mine = epoch.current
    setSpeaking(true)

    // Syntesen af NÆSTE stykke sættes i gang før det nuværende spilles.
    let ahead: Promise<{ uri: string; provider: string } | null> | null = null
    const synth = (text: string) => {
      if (!config) return Promise.resolve(null)
      return synthesizeTtsToFile(config, clampForSpeech(stripForSpeech(text)))
        .catch(() => null)
    }

    while (queue.current.length && epoch.current === mine) {
      const text = queue.current.shift() as string
      const got = ahead ? await ahead : await synth(text)
      if (epoch.current !== mine) {
        if (got) forgetSpeech(got.uri)
        return
      }
      ahead = queue.current.length ? synth(queue.current[0] as string) : null
      let played = false
      if (got) {
        setProvider(got.provider)
        const clip = playSpeech(got.uri)
        cancel.current = clip.cancel
        played = await clip.done
      }
      if (!played && epoch.current === mine) await speakNative(clampForSpeech(stripForSpeech(text)))
    }

    if (epoch.current !== mine) {
      if (ahead) void ahead.then(file => { if (file) forgetSpeech(file.uri) })
      return
    }
    cancel.current = null
    busy.current = false
    setSpeaking(false)
    if (noMore.current && !queue.current.length) doneRef.current()
  }, [config, speakNative])

  const enqueue = useCallback((text: string) => {
    const t = (text || '').trim()
    if (!t) return
    queue.current.push(t)
    void pump()
  }, [pump])

  const finish = useCallback(() => {
    noMore.current = true
    // Kom svaret uden en eneste replik — fx kun en kodeblok — skal der stadig
    // meldes færdig, ellers venter samtalen for evigt på en lyd der aldrig kom.
    if (!busy.current && !queue.current.length) doneRef.current()
  }, [])

  const stop = useCallback(() => {
    epoch.current += 1
    queue.current = []
    noMore.current = false
    busy.current = false
    cancel.current?.()
    cancel.current = null
    try { void Speech.stop().catch(() => undefined) } catch { /* ligegyldigt */ }
    setSpeaking(false)
  }, [])

  useEffect(() => stop, [stop])

  // En ny tur nulstilles gennem stop(), som samtalen kalder når den begynder
  // at lytte igen. Derfor er der ingen selvstændig reset her.

  return { enqueue, finish, stop, speaking, provider }
}
