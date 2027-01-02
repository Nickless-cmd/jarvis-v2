import { microphonePermission } from './microphonePermission'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Animated, AppState } from 'react-native'
import {
  useAudioRecorder,
  RecordingPresets,
} from 'expo-audio'
import {
  BARGE_POLL_MS, createBargeDetector, freshWatch, isPlaybackEcho, levelFromDb, utteranceStep,
} from './voiceActivity'
import { startCapture, stopCapture, recordingDb, forgetRecording, trimInterruption } from './audioCapture'
import { takeSpeakable } from './speechQueue'
import { stopReading } from './readAloud'
import { useSpeechPlayer } from './useSpeechPlayer'
import type { ApiConfig } from './types'
import type { ContentBlock } from './sseProtocol'
import { transcribeAudio } from './voiceApi'

/** Hænderfri samtale. Tilstandsmaskine hvile→lyt→transskriber→tænk→tal→(loop).
 *  STT→/transcribe, TTS→ElevenLabs via useSpeechPlayer. Fejl → idle MED en
 *  grund; brækker aldrig UI. Composer-diktering ejes af en separat hook. */

export type VoiceState = 'idle' | 'listening' | 'transcribing' | 'thinking' | 'speaking'

const _SILENCE_MS = 1000
const _MAX_UTTERANCE_MS = 30000
const _SPEECH_DB = -40
/** Hvor tit niveauet aflæses. Det SKAL hentes selv med getStatus(): status-
 *  tilbagekaldet på useAudioRecorder bærer ikke metering og fyrer først når
 *  optagelsen slutter — hænderfri var bygget på det og stoppede derfor aldrig. */
const _POLL_MS = 120
// Ret op for den første måleperiode og den korte optakt til en stavelse.
const _PRE_ROLL_MS = 180
/** Hvor mange tomme runder hænderfri prøver igen efter, før den holder inde.
 *  Nul ville betyde at én pause afsluttede samtalen — så var den ikke
 *  hænderfri. Uendeligt ville betyde en mikrofon der står åben i stuen resten
 *  af dagen. Én ekstra runde er pausen man holder når man tænker. */
const _EMPTY_ROUNDS = 1

export interface VoiceStreamDeps {
  status: string
  blocks: ContentBlock[]
  runId?: string | null
  completed?: { runId: string; text: string } | null
  session?: string | null
  toolBusy?: boolean
  followup?: (text:string, run:string, signal:AbortSignal) => Promise<string>
  sendMessage: (text: string, signal?: AbortSignal, final?: (text:string)=>void) =>
    void | Promise<void | { runId: string } | { draft: true; reason: string }>
  extractText: (blocks: ContentBlock[]) => string
  /** Læs alle svar i den valgte samtale højt, også når de blev skrevet. */
  readAllResponses?: boolean
  scope?: string
}

export function useVoiceConversation(config: ApiConfig | null | undefined, deps: VoiceStreamDeps) {
  const [state, setState] = useState<VoiceState>('idle')
  const [lastTranscriber, setLastTranscriber] = useState('')
  const [active, setActive] = useState(false)
  const [problem, setProblem] = useState<string>('')
  // Niveauet er en Animated.Value og ikke React-tilstand: det opdateres ~8
  // gange i sekundet, og at rendre hele skærmen så tit for at puste en kugle op
  // ville koste mere end den er værd.
  const [level] = useState(() => new Animated.Value(0))

  const awaitingRef = useRef(false)
  const expectedRun = useRef<string | null>(null)
  const currentRun = useRef(deps.runId)
  useLayoutEffect(() => { currentRun.current = deps.runId }, [deps.runId])
  const [accepted, setAccepted] = useState(0)
  const spoken = useRef('')
  const exitRef = useRef<() => void>(() => {})
  const interruption = useRef<{ startMs: number; spoken: string } | null>(null)
  const sawWorkingRef = useRef(false)
  const activeRef = useRef(active)
  const turn = useRef(0)
  const monitorTurn = useRef(0)
  const starting = useRef(false)
  const stopping = useRef(false)
  const upload = useRef<AbortController | null>(null)
  const background = useRef<{run:string; listening:boolean} | null>(null)
  const pending = useRef('')
  const followup = useRef(deps.followup)
  useLayoutEffect(() => { followup.current = deps.followup }, [deps.followup])
  const send = useRef(deps.sendMessage)
  useLayoutEffect(() => { send.current = deps.sendMessage }, [deps.sendMessage])
  // Optageren KØRER (native), uafhængigt af hvad React har nået at rendere.
  // Og: brugeren HOLDER knappen. De to skal spørges med refs, ikke med state —
  // se startListening for hvorfor.
  const recordingRef = useRef<ReturnType<typeof useAudioRecorder> | null>(null)
  const wantRef = useRef(false)
  const startedAtRef = useRef(0)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const bargeRef = useRef<ReturnType<typeof setInterval> | null>(null)
  // Blev overvågeren faktisk sat i gang? Uden dette ville stop() blive kaldt på
  // en optager der aldrig kørte, hver gang samtalen skiftede tilstand.
  const monitorOnRef = useRef(false)
  const interruptRef = useRef<((startMs?: number) => void) | undefined>(undefined)
  const detector = useRef<ReturnType<typeof createBargeDetector> | null>(null)
  const emptyRoundsRef = useRef(0)
  const stopListeningRef = useRef<(() => Promise<void>) | undefined>(undefined)
  const startListeningRef = useRef<(() => Promise<void>) | undefined>(undefined)

  // Lukning eller et manuelt tryk annullerer også en planlagt genstart.
  const resume = useCallback((delay: number) => {
    const id = turn.current
    setTimeout(() => {
      if (id === turn.current && activeRef.current) void startListeningRef.current?.()
    }, delay)
  }, [])

  // Talen er færdig. I hænderfri lytter vi igen med det samme — det er dét der
  // gør det til en samtale frem for en række enkeltbeskeder.
  const onSpoken = useCallback(() => {
    if (recordingRef.current || stopping.current) return
    setState('idle')
    if (activeRef.current) {
      resume(180)
    }
  }, [resume])
  const speech = useSpeechPlayer(config, onSpoken)

  // Optageren der fanger DET DU SIGER. Androids kilde til TALEGENKENDELSE:
  // standardkilden («mic») kører niveaustyring beregnet på musik og pumper
  // baggrundsstøj op i pauserne — netop dét whisper tager fejl af.
  const recorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
    android: { ...RecordingPresets.HIGH_QUALITY.android, audioSource: 'voice_recognition' },
  })

  // VOICE_COMMUNICATION beder Android om ekkoannullering, hvis enheden
  // understøtter det. Ved afbrydelse fortsætter vi i samme optagelse, så
  // brugerens første ord er med, når resten af ytringen er færdig.
  const monitor = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
    android: { ...RecordingPresets.HIGH_QUALITY.android, audioSource: 'voice_communication' },
  })

  const stopPoll = useCallback(() => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null }
  }, [])
  const stopBarge = useCallback(() => {
    monitorTurn.current += 1
    detector.current?.stop()
    detector.current = null
    if (bargeRef.current) { clearInterval(bargeRef.current); bargeRef.current = null }
    if (!monitorOnRef.current) return
    monitorOnRef.current = false
    void stopCapture(monitor)
  }, [monitor])

  // Svaret læses højt MENS det skrives. Det er ikke pynt: på et langt svar er
  // ventetiden ellers mange sekunders tavshed, og i en samtale ligner tavshed
  // at noget er gået i stykker.
  //
  // Teksten skal opsamles undervejs, for klienten rydder blokkene i SAMME
  // opdatering som den sætter status til 'done' (persistAssistantSnapshot:
  // `{ ...prev, status, blocks: [] }`) — svaret flyttes over i den persisterede
  // historik. Læser man først dér, er der intet tilbage.
  const lastTextRef = useRef('')
  const takenRef = useRef(0)
  useEffect(() => {
    if (!deps.readAllResponses && !activeRef.current) {
      if (!awaitingRef.current && !speech.speaking) return
      awaitingRef.current = false
      sawWorkingRef.current = false
      speech.stop()
      setState('idle')
    }
  }, [deps.readAllResponses])

  useEffect(() => {
    if (!deps.readAllResponses || activeRef.current || deps.status !== 'working') return
    if (!awaitingRef.current) {
      expectedRun.current = null
      awaitingRef.current = true
      sawWorkingRef.current = false
      takenRef.current = 0
      lastTextRef.current = ''
    }
  }, [deps.readAllResponses, deps.status])

  useEffect(() => {
    if (!awaitingRef.current) return
    const id = expectedRun.current
    const saved = id && deps.completed?.runId === id ? deps.completed : null
    // En gammel Desk-tur kan stadig være synlig, når den nye tekst er
    // accepteret. Afspil kun blokke fra den kvitterede tur.
    if (id && !saved && deps.runId !== id) return
    const full = saved?.text ?? deps.extractText(deps.blocks)
    const enqueue = (text: string) => {
      spoken.current = (spoken.current + ' ' + text).slice(-4096)
      speech.enqueue(text)
    }
    if (deps.status === 'working' && !saved) {
      sawWorkingRef.current = true
      if (!id && deps.runId) expectedRun.current = deps.runId
      if (full) {
        // Et svar med værktøjskald kommer i FLERE runder, og hver runde
        // nulstiller blokkene (`message_start` → `blocks: []`). Teksten
        // begynder altså forfra, mens min optælling af «hvor langt er jeg
        // nået» pegede ind i den forrige runde. Resultatet var at intet blev
        // sagt undervejs — og at slutningen kunne blive læst op fra midten.
        //
        // Kendetegnet er at den nye tekst ikke er en forlængelse af den gamle.
        if (!full.startsWith(lastTextRef.current.slice(0, takenRef.current))) {
          takenRef.current = 0
        }
        lastTextRef.current = full
      }
      const r = takeSpeakable(lastTextRef.current, takenRef.current, false)
      takenRef.current = r.taken
      if (r.chunks.length) {
        r.chunks.forEach(enqueue)
        setState('thinking')
      }
      return
    }
    // ALT andet end 'working' er slut. Kun 'done' og 'idle' ville efterlade
    // stemmen ventende for evigt på et afbrudt eller fejlet run — og NÆSTE
    // svar ville så blive talt i stedet for dette.
    if (sawWorkingRef.current || saved) {
      awaitingRef.current = false
      sawWorkingRef.current = false
      const final = full || lastTextRef.current
      // Samme vagt ved afslutningen: peger optællingen ud over den tekst der
      // faktisk står her, ville resten blive sprunget over i stilhed.
      const from = final.startsWith(lastTextRef.current.slice(0, takenRef.current))
        ? takenRef.current : 0
      const r = takeSpeakable(final, from, true)
      r.chunks.forEach(enqueue)
      takenRef.current = 0
      lastTextRef.current = ''
      speech.finish()
    }
  }, [deps.status, deps.blocks, deps.completed, deps.runId, deps.extractText, speech, accepted])

  // Acknowledged POST only. Keep its final answer when the recorder takes
  // over, including when the stream reports a different inner run id.
  const deliver = useCallback(() => {
    if (!activeRef.current || !pending.current) return
    const text = pending.current
    pending.current = ''
    spoken.current = text.slice(-4096)
    speech.enqueue(text)
    speech.finish()
  }, [speech.enqueue, speech.finish])
  useEffect(() => {
    const job = background.current
    if (!active || !job) return
    if (deps.status === 'working' && deps.toolBusy && !job.listening &&
        !speech.speaking && state === 'thinking' && !stopping.current) {
      const timer = setTimeout(() => {
        if (job !== background.current || !activeRef.current) return
        job.listening = true
        awaitingRef.current = false
        void startListeningRef.current?.()
      }, 240)
      return () => clearTimeout(timer)
    }
    if (deps.status === 'error' || deps.status === 'interrupted') background.current = null
  }, [deps.toolBusy, deps.status, active, state, speech.speaking, accepted])
  useEffect(() => {
    if (pending.current && !starting.current && !stopping.current && !recordingRef.current) deliver()
  }, [state, accepted, deliver])

  /**
   * Pulsslaget mens DU taler. Det henter niveauet selv, fordi optagerens
   * status-tilbagekald ikke bærer metering — se voiceActivity.ts.
   *
   * Maks-længden ligger her og gælder BEGGE tilstande: også et fastholdt tryk
   * skal have en ende, ellers kan mikrofonen stå åben ubemærket.
   */
  const startCapturePoll = useCallback((alreadySpeaking = false) => {
    stopPoll()
    let watch = { ...freshWatch(), sawSpeech: alreadySpeaking }
    let smooth = 0
    pollRef.current = setInterval(() => {
      const source = recordingRef.current
      if (!source) { stopPoll(); return }
      const db = recordingDb(source)
      if (db == null) {
        recordingRef.current = null
        stopPoll()
        level.setValue(0)
        void stopCapture(source)
        setProblem('Mikrofonen blev afbrudt. Tryk for at prøve igen.')
        setState('idle')
        return
      }
      // Udjævnet, fordi målingerne kommer i spring — et spring i kuglens
      // størrelse ville læses som en fejl frem for som din stemme.
      smooth += (levelFromDb(db) - smooth) * 0.4
      level.setValue(smooth)
      const now = Date.now()
      const r = utteranceStep(watch, db, now, { speechDb: _SPEECH_DB, silenceMs: _SILENCE_MS, onsetMs: 80 })
      watch = r.watch
      if (pending.current && !watch.sawSpeech && watch.onset == null && db < _SPEECH_DB) {
        recordingRef.current = null
        stopPoll()
        level.setValue(0)
        const id = turn.current
        void stopCapture(source).then(() => {
          if (id !== turn.current || !activeRef.current) return
          setState('thinking')
          deliver()
        })
        return
      }
      if (r.ended) { void stopListeningRef.current?.(); return }
      if (now - startedAtRef.current >= _MAX_UTTERANCE_MS) {
        if (watch.sawSpeech) { void stopListeningRef.current?.(); return }
        // Upload aldrig et halvt minut stilhed til genkendelse.
        recordingRef.current = null
        stopPoll()
        level.setValue(0)
        void stopCapture(source)
        setProblem('Jeg hørte ikke noget. Tryk for at tale igen.')
        setState('idle')
      }
    }, _POLL_MS)
  }, [stopPoll, level, deliver])

  /** Pulsslaget mens HAN taler: hører efter om du taler hen over ham. */
  const startBargePoll = useCallback(async () => {
    if (bargeRef.current || !activeRef.current || recordingRef.current || stopping.current) return
    const id = ++monitorTurn.current
    try {
      const wanted = () => id === monitorTurn.current && activeRef.current
      if (!await startCapture(monitor, wanted, true)) return
      if (!wanted()) { void stopCapture(monitor); return }
      monitorOnRef.current = true
    } catch { return }   // kan ikke lytte imens — så kan man trykke i stedet
    const started = Date.now()
    const check = createBargeDetector(speech.duck)
    detector.current = check
    bargeRef.current = setInterval(() => {
      if (id !== monitorTurn.current || !monitorOnRef.current) return
      const db = recordingDb(monitor)
      if (db == null) { stopBarge(); return }
      const onset = check.sample(db, Date.now())
      if (onset !== null) interruptRef.current?.(Math.max(0, onset - started - _PRE_ROLL_MS))
    }, BARGE_POLL_MS)
  }, [monitor, stopBarge, speech.duck])

  const stopListening = useCallback(async () => {
    wantRef.current = false
    const source = recordingRef.current
    if (!source) return
    const clip = interruption.current
    interruption.current = null
    recordingRef.current = null
    stopPoll()
    level.setValue(0)
    const id = turn.current
    stopping.current = true
    setState('transcribing')
    try {
      let uri = await stopCapture(source, true)
      if (id !== turn.current || !uri || !config) {
        forgetRecording(uri)
        if (id !== turn.current) return
        setProblem('Der kom ingen optagelse ud af mikrofonen.')
        setState('idle'); return
      }
      if (clip) {
        try {
          uri = await trimInterruption(uri, clip.startMs)
        } catch {
          if (id === turn.current) {
            setProblem('Kunne ikke isolere din stemme. Tryk og gentag.')
            setState('idle')
          }
          return
        }
        if (id !== turn.current) { forgetRecording(uri); return }
      }
      upload.current = new AbortController()
      const r = await transcribeAudio(config, uri, upload.current).finally(() => forgetRecording(uri))
      if (id !== turn.current) return
      setLastTranscriber(r.provider || '')
      // «Tom optagelse» og «du sagde ikke noget» så ens ud, og det er netop
      // forskellen på en fejl og på stilhed. Serveren skelner allerede.
      if (r.status !== 'ok') {
        setProblem(`Lyden nåede frem, men kunne ikke bruges (${r.error || 'ukendt grund'}).`)
        setState('idle'); return
      }
      const text = (r.text || '').trim()
      if (!text || (clip && isPlaybackEcho(text, clip.spoken))) {
        setProblem('Jeg hørte ikke noget.')
        setState('idle')
        // En pause må ikke afslutte samtalen — men mikrofonen må heller ikke
        // stå åben i det uendelige, så der er en grænse.
        if (activeRef.current && emptyRoundsRef.current < _EMPTY_ROUNDS) {
          emptyRoundsRef.current += 1
          resume(400)
        } else {
          emptyRoundsRef.current = 0
        }
        return
      }
      emptyRoundsRef.current = 0
      stopping.current = false
      setState('thinking')
      takenRef.current = 0
      lastTextRef.current = ''
      expectedRun.current = null
      spoken.current = ''
      sawWorkingRef.current = false
      try {
        const previous = background.current
        if (previous?.listening && previous.run && followup.current) {
          const answer = await followup.current(text, previous.run, upload.current.signal)
          if (id !== turn.current) return
          spoken.current = answer.slice(-4096)
          speech.enqueue(answer)
          if (pending.current) deliver()
          else speech.finish()
          return
        }
        if (pending.current) deliver()
        const job = {run:'', listening:false}
        if (followup.current) background.current = job
        const receipt = followup.current
          ? await send.current(text, upload.current.signal, final => {
              if (background.current !== job || !activeRef.current) return
              background.current = null
              if (!job.listening && expectedRun.current === job.run && job.run === currentRun.current) return
              awaitingRef.current = false
              const prefix = lastTextRef.current.slice(0, takenRef.current)
              pending.current = (prefix && final.startsWith(prefix) ? final.slice(prefix.length) : final).trim()
              if (!pending.current && !recordingRef.current) speech.finish()
              setAccepted(value => value + 1)
            })
          : deps.runId !== undefined
            ? await send.current(text, upload.current.signal)
            : await send.current(text)
        if (id !== turn.current) return
        if (receipt && 'draft' in receipt) {
          exitRef.current()
          return
        }
        job.run = receipt?.runId ?? ''
        if (followup.current && job !== background.current) return
        expectedRun.current = receipt?.runId ?? null
        awaitingRef.current = true
        // Et kort svar kan være gemt før serverens kvittering når hooken.
        setAccepted(value => value + 1)
      } catch {
        if (id !== turn.current) return
        awaitingRef.current = false
        setProblem('Beskeden kunne ikke sendes. Tjek forbindelsen og prøv igen.')
        setState('idle')
      }
    } catch (e) {
      if (id !== turn.current) return
      setProblem(`Kunne ikke forstå lyden (${(e as Error)?.message || 'ukendt fejl'}).`)
      setState('idle')
    } finally {
      if (id === turn.current) {
        stopping.current = false
        upload.current = null
      }
    }
  }, [config, deps.runId, stopPoll, level, resume, deliver, speech.enqueue, speech.finish])
  useEffect(() => { stopListeningRef.current = stopListening }, [stopListening])

  const startListening = useCallback(async () => {
    if (!config || recordingRef.current || starting.current || stopping.current) return
    starting.current = true
    const id = ++turn.current
    // Trykket registreres FØR den asynkrone opstart. At bede om
    // mikrofon-tilladelse og forberede optageren tager et øjeblik, og et kort
    // tryk kunne nå at blive sluppet inden da. stopListening spurgte før React'
    // tilstand, som endnu stod på 'idle', og gjorde derfor ingenting — så
    // optagelsen kørte videre for evigt bag et overlay der sagde «Lytter…».
    // Et hurtigt tryk er den mest almindelige måde at trykke på en knap.
    wantRef.current = true
    if (background.current?.run) background.current.listening = true
    // At begynde at lytte er også at afbryde. Køen smides væk her, så et svar
    // han er blevet træt af ikke fortsætter oven i det næste spørgsmål.
    stopBarge()
    stopReading()
    speech.stop()
    awaitingRef.current = false
    sawWorkingRef.current = false
    setProblem('')
    try {
      const perm = await microphonePermission()
      if (id !== turn.current) return
      if (!perm.granted) {
        wantRef.current = false
        setProblem('Jeg må ikke bruge mikrofonen. Giv appen adgang i telefonens indstillinger.')
        setState('idle'); return
      }
      if (!await startCapture(recorder, () => id === turn.current)) return
      if (id !== turn.current) { void stopCapture(recorder); return }
      startedAtRef.current = Date.now()
      recordingRef.current = recorder
      setState('listening')
      startCapturePoll()
      // Nået at slippe imens? Så stop nu — ellers hænger optagelsen.
      if (!wantRef.current) void stopListeningRef.current?.()
    } catch (e) {
      if (id !== turn.current) return
      wantRef.current = false
      recordingRef.current = null
      setProblem(`Kunne ikke starte optagelsen (${(e as Error)?.name || 'ukendt fejl'}).`)
      setState('idle')
    } finally {
      if (id === turn.current) starting.current = false
    }
  }, [config, recorder, speech.stop, startCapturePoll, stopBarge])
  useEffect(() => { startListeningRef.current = startListening }, [startListening])

  // Lyt efter afbrydelse mens han taler i hænderfri samtale.
  useEffect(() => {
    if (speech.speaking && active && speech.provider !== 'device') void startBargePoll()
    else stopBarge()
  }, [speech.speaking, speech.provider === 'device', active, startBargePoll, stopBarge])

  // Afslut er ikke det samme som at sende. Kassér både igangværende
  // optagelser og sene transskriptioner, også ved skærmskift.
  const discard = useCallback(() => {
    activeRef.current = false
    pending.current = ''
    background.current = null
    turn.current += 1
    starting.current = false
    stopping.current = false
    wantRef.current = false
    upload.current?.abort()
    upload.current = null
    stopPoll()
    stopBarge()
    level.setValue(0)
    interruption.current = null
    const source = recordingRef.current
    recordingRef.current = null
    if (source) void stopCapture(source)
  }, [stopPoll, stopBarge, level])
  useEffect(() => discard, [discard])

  /** Afbryd ham midt i et svar. I hænderfri går vi direkte over til at lytte —
   *  det er dét man vil, når man afbryder nogen. */
  const interrupt = useCallback((startMs?: number) => {
    if (!activeRef.current || recordingRef.current || stopping.current) return
    if (background.current?.run) background.current.listening = true
    const promote = startMs != null && monitorOnRef.current
    // Flyt ejerskabet før oprydning. stopBarge standser nu kun måleren.
    if (promote) monitorOnRef.current = false
    speech.stop()
    stopBarge()
    awaitingRef.current = false
    sawWorkingRef.current = false
    takenRef.current = 0
    lastTextRef.current = ''
    if (promote) {
      turn.current++
      interruption.current = { startMs, spoken: spoken.current }
      recordingRef.current = monitor
      startedAtRef.current = Date.now()
      setProblem('')
      setState('listening')
      startCapturePoll(true)
      return
    }
    setState('idle')
    void startListeningRef.current?.()
  }, [speech.stop, stopBarge, monitor, startCapturePoll])
  useLayoutEffect(() => { interruptRef.current = interrupt }, [interrupt])

  const enter = useCallback(() => {
    if (activeRef.current) return
    activeRef.current = true
    emptyRoundsRef.current = 0
    setLastTranscriber('')
    setActive(true)
    setProblem('')
    setState('idle')
    resume(100)
  }, [resume])
  const exit = useCallback(() => {
    discard()
    setLastTranscriber('')
    setActive(false)
    awaitingRef.current = false
    sawWorkingRef.current = false
    takenRef.current = 0
    lastTextRef.current = ''
    speech.stop()
    setState('idle')
  }, [speech.stop, discard])

  useLayoutEffect(() => { exitRef.current = exit }, [exit])

  const oldSession = useRef(deps.session)
  useLayoutEffect(() => {
    if (oldSession.current && oldSession.current !== deps.session) exit()
    oldSession.current = deps.session
  }, [deps.session, exit])
  const identity = [deps.scope, config?.apiBaseUrl, config?.authToken] as const
  const previous = useRef(identity)
  useLayoutEffect(() => {
    if (identity.some((value, i) => value !== previous.current[i])) exit()
    previous.current = identity
  }, [deps.scope, config?.apiBaseUrl, config?.authToken, exit])

  // Et afvist eller køsat kald kan vende tilbage uden en eneste stream-event.
  // Stop ventetilstanden uden at sende beskeden endnu en gang.
  useEffect(() => {
    if (state !== 'thinking' || sawWorkingRef.current || !awaitingRef.current) return
    const id = turn.current
    const timeout = setTimeout(() => {
      if (turn.current !== id || !awaitingRef.current || sawWorkingRef.current) return
      awaitingRef.current = false
      setState('idle')
      setProblem('Svaret er ikke startet. Se samtalen, før du prøver igen.')
    }, 15000)
    return () => clearTimeout(timeout)
  }, [state, deps.status, accepted])

  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state === 'background' && activeRef.current) exit()
    })
    return () => subscription.remove()
  }, [exit])

  // Afspilningen ejer 'speaking'. Uden dette ville kuglen falde til ro mellem
  // to sætninger, selv om han stadig er midt i et svar.
  const shown: VoiceState = speech.speaking && state !== 'listening' ? 'speaking' : state

  return {
    active, state: shown, level, problem,
    lastProvider: speech.provider, lastTranscriber,
    enter, exit, interrupt: () => interrupt(), startListening, stopListening,
  }
}
