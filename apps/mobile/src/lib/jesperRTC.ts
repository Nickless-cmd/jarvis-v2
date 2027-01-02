import type { WebRTCConnection } from '@elevenlabs/client'
import { AppState } from 'react-native'
import { speechInput } from './speechLevel'
import { microphonePermission } from './microphonePermission'
import { reserveRtcAudio } from './rtcAudioSession'

export interface JesperRTC {
  conversationId: string
  end(): Promise<void>
  mute(muted: boolean): Promise<void>
  interrupt(): void
}

export interface JesperCallbacks {
  interrupted?(): void
  corrected?(before: string, after: string): void
  mode(speaking: boolean): void
  connected(conversationId: string): void
  closed(error?: string): void
  signal?: AbortSignal
  expectedConversationId?: string
  userId?: string
  dynamicVariables?: Record<string, string | number | boolean>
  message?(role: 'user' | 'agent', text: string): void
}

const failed = 'Kunne ikke forbinde til Jesper. Prøv igen.'
const interrupted = 'Forbindelsen til Jesper blev afbrudt.'
const cancelled = 'Samtalen blev lukket.'

/** Må kun kaldes efter brugerens aktive valg. signal lukker også under opstart. */
export async function openJesperRTC(token: string, callbacks: JesperCallbacks): Promise<JesperRTC> {
  const { signal } = callbacks
  const inactive = () => signal?.aborted || AppState.currentState !== 'active'
  if (inactive()) throw new Error(cancelled)
  if (!token.trim()) throw new Error(failed)
  const releaseAudio = reserveRtcAudio()

  let rtc: WebRTCConnection | undefined
  let stopAudio: (() => Promise<void>) | undefined
  let subscription: ReturnType<typeof AppState.addEventListener> | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let activity: ReturnType<typeof setInterval> | undefined
  let closed: Promise<void> | undefined
  let problem: string | undefined
  let cancelStartup!: () => void
  const closing = new Promise<never>((_, reject) => {
    cancelStartup = () => reject(new Error(cancelled))
  })
  // En tilladelsesdialog kan selv udløse Androids baggrundsevent.
  // Kontrollér aktiviteten igen bagefter, inden der oprettes lyd eller netværk.
  const abort = () => { void finish() }
  function finish(error?: string): Promise<void> {
    if (closed) return closed
    problem = error
    clearInterval(activity)
    clearTimeout(timer)
    signal?.removeEventListener('abort', abort)
    subscription?.remove()
    closed = Promise.resolve().then(async () => {
      try { await stopAudio?.() } catch { /* frigiv også ved native fejl */ }
      releaseAudio()
      callbacks.closed(error)
    })
    cancelStartup()
    try { rtc?.close() } catch { /* forbindelsen er allerede lukket */ }
    return closed
  }
  async function connect() {
    const permission = await microphonePermission()
    if (inactive() || closed) throw new Error(cancelled)
    if (!permission.granted) {
      problem = 'Giv Jarvis adgang til mikrofonen for at tale med Jesper.'
      throw new Error(problem)
    }
    subscription = AppState.addEventListener('change', state => {
      if (state !== 'active') abort()
    })
    // index.js registrerer WebRTC-globalerne før den første samtale.
    const { AndroidAudioTypePresets, AudioSession } = require('@livekit/react-native') as typeof import('@livekit/react-native')
    const { WebRTCConnection } = require('@elevenlabs/client') as typeof import('@elevenlabs/client')
    await AudioSession.configureAudio({
      android: {
        preferredOutputList: ['bluetooth', 'headset', 'speaker', 'earpiece'],
        audioTypeOptions: AndroidAudioTypePresets.communication,
      },
      ios: { defaultOutput: 'speaker' },
    })
    if (closed || inactive()) throw new Error(cancelled)
    const starting = AudioSession.startAudioSession()
    stopAudio = async () => {
      await starting.catch(() => {})
      await AudioSession.stopAudioSession()
    }
    await starting
    if (closed || inactive()) throw new Error(cancelled)
    timer = setTimeout(() => { void finish(failed) }, 35000)
    const connection = await WebRTCConnection.create({
      conversationToken: token,
      connectionType: 'webrtc',
      userId: callbacks.userId,
      dynamicVariables: callbacks.dynamicVariables,
      // På SDK'ets transportlag betyder dette kun, at LiveKit ikke selv må
      // starte mikrofonen ved SignalConnected. Der sendes intet text_only
      // override til agenten. create() kan afslutte længe efter et annulleret kald.
      textOnly: true,
    })
    if (closed || inactive()) {
      connection.close()
      throw new Error(cancelled)
    }
    rtc = connection
    const room = connection.getRoom()
    const { conversationId } = connection
    if (!conversationId || (callbacks.expectedConversationId && conversationId !== callbacks.expectedConversationId)) {
      throw new Error(failed)
    }
    let speaking = false
    const restore = new Map<string, number>()
    function listen() {
      for (const [id, volume] of restore) room.remoteParticipants.get(id)?.setVolume(volume)
      restore.clear()
      speaking = false
      callbacks.mode(false)
    }
    connection.onDisconnect(({ reason }) => { void finish(reason === 'error' ? interrupted : undefined) })
    connection.onModeChange(mode => {
      if (closed) return
      if (mode === 'listening') listen()
      else if (!restore.size) {
        speaking = true
        callbacks.mode(true)
      }
    })
    // BaseConnection gemmer ellers alle udgående hændelser i en kø.
    connection.onOutgoingMessage(() => {})
    connection.onMessage(event => {
      if (closed) return
      switch (event.type) {
        case 'ping':
          void connection.sendMessage({ type: 'pong', event_id: event.ping_event.event_id })
          break
        case 'interruption':
          callbacks.interrupted?.()
          listen()
          break
        case 'user_transcript':
          callbacks.message?.('user', event.user_transcription_event.user_transcript)
          break
        case 'agent_response_correction': {
          const correction = event.agent_response_correction_event
          callbacks.corrected?.(correction.original_agent_response, correction.corrected_agent_response)
          break
        }
        case 'agent_response':
          callbacks.message?.('agent', event.agent_response_event.agent_response)
          break
        case 'error':
          void finish(interrupted)
          break
      }
    })
    const publication = await room.localParticipant.setMicrophoneEnabled(true, speechInput)
    const track = publication?.track
    if (closed || inactive()) {
      track?.stop()
      throw new Error(cancelled)
    }
    if (!track) throw new Error(failed)
    clearTimeout(timer)
    activity = setInterval(() => {
      if (closed || inactive() || speaking) return
      void connection.sendMessage({type:'user_activity'}).catch(() => { void finish(interrupted) })
    },20000)
    callbacks.connected(conversationId)
    return {
      conversationId,
      end: () => finish(),
      async mute(muted: boolean) {
        if (closed) return
        try {
          if (muted) await track.mute()
          else await track.unmute()
          if (closed) track.stop()
        } catch {
          await finish(interrupted)
          throw new Error(interrupted)
        }
      },
      interrupt() {
        if (closed || !speaking) return
        // WebRTC-afbrydelser styres af agentens VAD. Giv straks talerum
        // lokalt, og gendan lydstyrken ved næste lyttetilstand.
        for (const [id, remote] of room.remoteParticipants) {
          restore.set(id, remote.getVolume() ?? 1)
          remote.setVolume(0)
        }
        speaking = false
        callbacks.mode(false)
        void connection.sendMessage({ type: 'user_activity' })
      },
    }
  }

  signal?.addEventListener('abort', abort)
  try {
    return await Promise.race([connect(), closing])
  } catch {
    // Netværksfejl kan rumme en URL eller token. Send kun egne tekster til UI.
    const message = problem ?? (closed || inactive() ? cancelled : failed)
    await finish(message)
    throw new Error(message)
  }
}
