import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { hentKodeAdgang } from '../lib/apiClient'
import { audioChoices } from '../lib/voicePreferences'
import { stopReading } from '../lib/readAloud'
import { speechEngine, type Phase } from '../lib/speechEngine'
import { useVoiceTurn, type Options } from './useVoiceTurn'
import { useEngineTurn } from './useEngineTurn'

type LiveState = Phase | 'failed' | null

export function useCompanionVoice(opts: Options) {
  const { config, mode, sessions } = opts
  const [phase, setPhase] = useState<LiveState>(null)
  const [caption, setCaption] = useState('')
  const [problem, setProblem] = useState('')
  const [muted, setMuted] = useState(false)
  const [full, setFull] = useState(false)
  const [restricted, restrict] = useState(false)
  const classic = useVoiceTurn(phase ? { ...opts, settings:{ ...opts.settings, stemme:false } } : opts)
  const generation = useRef(0)
  const call = useRef<ReturnType<typeof speechEngine> | null>(null)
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
  useLayoutEffect(() => { latest.current = opts })
  useLayoutEffect(() => {
    setPhase(null)
    return shutdown
  }, [config,mode])
  useEffect(() => {
    if (!phase || phase === 'failed') return
    const awake = require('expo-keep-awake') as typeof import('expo-keep-awake')
    const tag = 'jesper-live-' + generation.current
    const started = awake.activateKeepAwakeAsync(tag)
    void started.catch(() => {})
    const release = () => { void started.then(() => awake.deactivateKeepAwake(tag)).catch(() => {}) }
    return release
  }, [!!phase && phase !== 'failed'])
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
      setMuted(false)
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
      call.current = speechEngine(config, {
        closed:failed,
        state:next => { if (current()) setPhase(next) },
        receive(text, reply) {
          if (!current() || latest.current.sessions.activeId !== sessionId) {
            failed('Samtalen skiftede. Åbn den igen.')
            return
          }
          setCaption('Du · ' + text.slice(0,200))
          turn.receive(text,(piece,final) => {
            if (!current()) return
            if (piece.trim()) setCaption('Jarvis · ' + piece.trim().slice(0,200))
            reply(piece,final)
          })
        },
      })
    } catch { failed('Kunne ikke åbne liveopkaldet. Prøv igen.') }
    finally { if (generation.current === id) starting.current = false }
  }
  const toggle = async () => {
    const active = call.current
    if (!active) return
    const value = await active.toggleMute()
    if (call.current === active) setMuted(value)
  }
  const live = phase && {
    phase, caption, muted, restricted, full, toggle, retry:enter,
    classic: () => { exit(); classic.enter() },
  }
  if (!live) return { ...classic, enter, exit, live:undefined }
  return {
    ...classic, active:true, live, enter, exit, problem,
    state: phase === 'failed' || phase === 'connecting' || !phase ? 'idle' as const : phase,
    lastProvider:'', lastTranscriber:'',
    interrupt: () => { if (phase === 'speaking') { turn.reset(); call.current?.interrupt() } },
  }
}
