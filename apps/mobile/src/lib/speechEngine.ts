import { resumeSpeech } from './resumeSpeech'
import { apiFetch } from './apiClient'
import { microphonePermission } from './microphonePermission'
import type { ApiConfig } from './types'
import type { JesperRTC } from './jesperRTC'

export type Phase = 'connecting' | 'listening' | 'thinking' | 'speaking'
type Credentials = { token:string; ticket:string; conversation_id:string }
export type EngineHandler = (text:string, reply:(delta:string, final:boolean)=>void)=>void
export type LiveHandlers = {
  caption?: (role:'user' | 'agent', text:string) => void
  corrected?: (before:string, after:string) => void
  interrupted?: () => void
  receive: EngineHandler
  state: (phase: Phase) => void
  closed: (message:string,retryable?:boolean) => void
}

// Audio goes to ElevenLabs over WebRTC. The phone owns the Jarvis turn and
// replies on a separate socket bound to that single conversation by the API.
export function speechEngine(config: ApiConfig, handlers: LiveHandlers) {
  const controller = new AbortController()
  let socket: WebSocket | undefined
  let rtc: JesperRTC | undefined
  let providerReady = false
  let bound = false
  let connected = false
  let pending = ''
  let speaking = false
  let current = ''
  let muted = false
  let reminder: ReturnType<typeof setTimeout> | undefined
  let error = 'Kunne ikke åbne liveforbindelsen. Prøv igen.'
  const live = () => !controller.signal.aborted
  const stop = () => {
    if (!live()) return
    clearTimeout(deadline)
    clearTimeout(reminder)
    controller.abort()
    try { socket?.close() } catch { /* Already closed. */ }
    void rtc?.end().catch(() => undefined)
  }
  const fail = (why?:string,retryable=false) => {
    if (!live()) return
    stop()
    if(retryable)handlers.closed(why || error,true)
    else handlers.closed(why || error)
  }
  const deadline = setTimeout(() => fail(undefined,true), 24000)
  const send = (packet: unknown) => {
    if (!live()) return
    try { socket!.send(JSON.stringify(packet)) } catch { fail() }
  }
  const state = () => {
    if (!live() || !connected) return
    handlers.state(speaking ? 'speaking' : current ? 'thinking' : 'listening')
  }
  const turn = (id: string, text: string) => {
    current = id
    speaking = false
    state()
    clearTimeout(reminder)
    let answered = false
    const reply = (delta:string, final:boolean) => {
      if (!live() || id !== current) return
      if (delta.trim()) { answered = true; clearTimeout(reminder) }
      if (delta || final) send({type:'answer',id,text:delta,final})
      if (final) {
        clearTimeout(reminder)
        current = ''
        if (!answered) state()
      }
    }
    reminder = setTimeout(() => {
      if (live() && current === id && !answered) reply('Jeg arbejder stadig på det. ', false)
    }, 12000)
    handlers.receive(text, reply)
  }
  const ready = () => {
    if (!live() || !rtc || !providerReady || connected) return
    clearTimeout(deadline)
    connected = true
    error = 'Liveopkaldet sluttede. Tryk for at ringe op igen.'
    state()
    if (pending) {
      const queued = JSON.parse(pending)
      pending = ''
      turn(queued.id, queued.text)
    }
  }
  const start = async () => {
    if (!(await microphonePermission()).granted) return fail('Giv Jarvis adgang til mikrofonen, og prøv igen.')
    if (!live()) return
    const url = new URL('/voice/engine/mobile', config.apiBaseUrl)
    if (url.protocol !== 'https:' || url.username || url.password) return fail('Liveopkald kræver HTTPS.')
    const wsUrl = url.toString().replace(/^https:/, 'wss:')
    error = 'Kunne ikke få adgang til Speech Engine. Tjek forbindelsen til Jarvis.'
    const offer = await apiFetch<Credentials>(config, '/voice/engine/token', {method:'POST',body:{}})
    if (!live()) return
    if (!offer?.token || !offer.ticket || !offer.conversation_id) return fail()
    error = 'Kunne ikke forbinde til Jarvis. Prøv igen.'
    const bridge = socket = new WebSocket(wsUrl)
    bridge.onopen = () => send({type:'bind',ticket:offer.ticket})
    bridge.onclose = bridge.onerror = () => fail()
    const begin = async () => {
      error = 'Kunne ikke forbinde til Jesper. Tjek netværket, og prøv igen.'
      const {openJesperRTC} = require('./jesperRTC') as typeof import('./jesperRTC')
      const session = await openJesperRTC(offer.token, {
        signal:controller.signal, expectedConversationId:offer.conversation_id,
        corrected: (before,after) => { if (live()) handlers.corrected?.(before,after) },
        interrupted: () => { if (live()) handlers.interrupted?.() },
        message: (role,text) => { if (live() && role==='user' && text.trim() && !/^[. …]+$/.test(text)) handlers.caption?.(role,text) },
        mode: value => { speaking = value; state() },
        connected: id => { if (id !== offer.conversation_id) fail() },
        closed: () => fail(),
      })
      if (!live() || session.conversationId !== offer.conversation_id) {
        await session.end()
        return fail()
      }
      rtc = session
      ready()
    }
    bridge.onmessage = event => {
      if (!live()) return
      try {
        const msg = JSON.parse(String(event.data))
        if (msg.type === 'bound' && !bound) {
          bound = true
          void begin().catch(() => fail())
        } else if (msg.type === 'ready' && bound) {
          providerReady = true
          ready()
        } else if (msg.type === 'turn' && bound && providerReady && typeof msg.id === 'string' &&
                   msg.id && typeof msg.text === 'string' && msg.text.trim()) {
          if (!connected) pending = String(event.data)
          else turn(msg.id,msg.text)
        } else if (msg.type === 'ping') send({type:'pong'})
        else if (msg.type === 'error') fail()
      } catch { fail() }
    }
  }
  handlers.state('connecting')
  void start().catch(() => fail())
  return {
    stop,
    resume:(text:string,signal:AbortSignal) => resumeSpeech(config,'elevenlabs',text,signal),
    interrupt: () => {
      if (!live() || !speaking) return
      clearTimeout(reminder)
      if (current) send({type:'answer',id:current,text:'',final:true})
      current = ''
      rtc?.interrupt()
    },
    async toggleMute() {
      if (!live() || !connected || !rtc) return false
      try {
        const next = !muted
        await rtc.mute(next)
        muted = next
      } catch { fail('Kunne ikke ændre mikrofonen. Opkaldet er lukket.') }
      return muted
    },
  }
}
