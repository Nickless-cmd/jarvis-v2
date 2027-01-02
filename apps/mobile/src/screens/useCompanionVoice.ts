import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { hentKodeAdgang } from '../lib/apiClient'
import { audioChoices, type LiveProvider } from '../lib/voicePreferences'
import { microphonePermission } from '../lib/microphonePermission'
import { stopReading } from '../lib/readAloud'
import { jarvisLive } from '../lib/jarvisLive'
import { keepLive } from '../lib/liveLink'
import { speechEngine, type Phase } from '../lib/speechEngine'
import { useVoiceTurn, type Options } from './useVoiceTurn'
import { useEngineTurn } from './useEngineTurn'

type LiveState = Phase | 'failed' | null

export function useCompanionVoice(opts: Options) {
  const { config, mode, sessions } = opts
  const [phase, setPhase] = useState<LiveState>(null)
  const [provider, setProvider] = useState<LiveProvider>('jesper')
  const [caption, setCaption] = useState('')
  const [problem, setProblem] = useState('')
  const changingMic = useRef(false)
  const [muted, setMuted] = useState(false)
  const [paused,setPaused] = useState(false)
  const [full, setFull] = useState(false)
  const [restricted, restrict] = useState(false)
  const classic = useVoiceTurn(phase ? { ...opts, settings:{ ...opts.settings, stemme:false } } : opts)
  const generation = useRef(0)
  const call = useRef<ReturnType<typeof keepLive> | null>(null)
  const latest = useRef(opts)
  const starting = useRef(false)
  const turn = useEngineTurn({...opts, settings: {
    ...opts.settings,
    thinkingMode: mode === 'chat' && opts.settings.thinkingMode === 'think' ? 'fast' : opts.settings.thinkingMode,
    vaerktoejer: full ? 'fuldt' : restricted ? 'samtale' : opts.settings.vaerktoejer,
  },
    onDraft: () => exit() })
  function shutdown() {
    generation.current++
    starting.current = false
    call.current?.stop()
    call.current = null
    setPaused(false)
    setCaption('')
    turn.reset()
  }
  function exit() {
    shutdown()
    setPhase(null)
    setMuted(false)
    setProblem('')
    classic.exit()
  }
  useLayoutEffect(() => {
    const old = latest.current.sessions.activeId
    latest.current = opts
    if (call.current && old && old !== sessions.activeId) exit()
  })
  useLayoutEffect(() => {
    setPhase(null)
    return shutdown
  }, [config,mode])
  useEffect(() => {
    if (!phase || phase === 'failed' || paused) return
    const awake = require('expo-keep-awake') as typeof import('expo-keep-awake')
    const tag = 'companion-live-' + generation.current
    const started = awake.activateKeepAwakeAsync(tag)
    void started.catch(() => {})
    const release = () => { void started.then(() => awake.deactivateKeepAwake(tag)).catch(() => {}) }
    return release
  }, [!!phase && phase !== 'failed',paused])
  useEffect(() => {
    if (!phase) return
    const sub = AppState.addEventListener('change', state => { if (state !== 'active') exit() })
    return () => sub.remove()
  }, [!!phase])
  // A locked or revoked Code session must never send a transcript elsewhere.
  useLayoutEffect(() => {
    if (phase && mode === 'code' && (!sessions.activeId || sessions.sessionLoadError)) exit()
  }, [mode,sessions.activeId,sessions.sessionLoadError,phase])

  async function enter() {
    if (!config || starting.current || call.current || classic.active) return
    starting.current = true
    const id = ++generation.current
    const current = () => generation.current === id && AppState.currentState === 'active'
    const failed = (message:string) => {
      if (!current()) return
      shutdown()
      setPhase('failed')
      setProblem(message)
    }
    try {
      const prefs = await audioChoices(config)
      if (!current()) return
      if (!prefs.live) { classic.enter(); return }
      classic.exit()
      stopReading()
      const engine = prefs.liveProvider ?? 'jesper'
      setProvider(engine)
      setMuted(false)
      // Androids egen tilladelsesdialog kan kort sætte appen i baggrunden.
      const permission = await microphonePermission()
      if (!current()) return
      if (!permission.granted) return failed('Giv Jarvis adgang til mikrofonen, og prøv igen.')
      setPhase('connecting')
      setProblem('')
      restrict(false)
      const want = mode === 'chat' && !!prefs.fullTools
      const rights = want ? await hentKodeAdgang(config).catch(() => null) : null
      if (!current()) return
      const allowed = mode === 'code' || (want && !!rights && (!rights.kraevAktivt || rights.kodeTilladt))
      setFull(allowed)
      restrict(want && !allowed)
      const sessionId = sessions.activeId || (mode === 'chat' ? (await opts.create()).id : '')
      if (!current()) return
      if (!sessionId || (latest.current.sessions.activeId && latest.current.sessions.activeId !== sessionId))
        return failed('Åbn samtalen igen, før du ringer op.')
      call.current = keepLive(events => {
        const handlers = {...events, closed:events.failed}
        const transport = engine === 'jarvis' ? jarvisLive(config,mode,handlers) : speechEngine(config,handlers)
        return {...transport, async mute(){await transport.toggleMute()}}
      }, {
        notice:setProblem,
        caption(role, text) {
          if (current()) setCaption((role === 'user' ? 'Du · ' : 'Jarvis · ') + text.trim().slice(-200))
        },
        corrected(before, after) {
          if (!current() || !before?.trim() || typeof after !== 'string') return
          setCaption(previous => previous === 'Jarvis · ' + before.trim().slice(0,200)
            ? (after.trim() ? 'Jarvis · ' + after.trim().slice(0,200) : '') : previous)
        },
        failed,
        state:next => { if (current()) setPhase(next) },
        receive(text, reply) {
          if (!current() || latest.current.sessions.activeId !== sessionId) {
            failed('Samtalen skiftede. Åbn den igen.')
            return
          }
          setCaption('Du · ' + text.slice(0,200))
          turn.receive(text,(piece,final) => {
            if (!current()) return
            if (engine === 'jesper' && piece.trim()) setCaption('Jarvis · ' + piece.trim().slice(0,200))
            reply(piece,final)
          })
        },
      }, current)
    } catch { failed('Kunne ikke åbne liveopkaldet. Prøv igen.') }
    finally { if (generation.current === id) starting.current = false }
  }
  const toggle = async () => {
    const active = call.current
    if (!active || changingMic.current || paused || phase === 'connecting') return
    changingMic.current = true
    try {
      const value = !muted
      await active.mute(value)
      if (call.current === active) setMuted(value)
    } finally { changingMic.current = false }
  }
  const live = phase && {
    provider, phase, caption, muted, restricted, full, toggle, retry:enter, paused,
    pause:() => {
      if (!call.current) return
      call.current.pause(!paused)
      setPaused(!paused)
      if (!paused || muted) setPhase('listening')
    },
    classic: () => { exit(); classic.enter() },
  }
  if (!live) return { ...classic, enter, exit, live:undefined }
  return {
    ...classic, active:true, live, enter, exit, problem,
    state: phase === 'failed' || phase === 'connecting' || !phase ? 'idle' as const : phase,
    lastProvider:'', lastTranscriber:'',
    interrupt: () => { if (phase === 'speaking') { call.current?.interrupt() } },
  }
}
