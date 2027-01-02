import { AppState } from 'react-native'
import type { MediaStream, MediaStreamTrack, RTCPeerConnection } from '@livekit/react-native-webrtc'
import { apiFetch } from './apiClient'
import { speechInput } from './speechLevel'
import { microphonePermission } from './microphonePermission'
import { reserveRtcAudio } from './rtcAudioSession'
import type { ApiConfig } from './types'

export interface JarvisRTC {
  send(packet: object): void
  end(): Promise<void>
  mute(muted: boolean): Promise<void>
  interrupt(): void
}

export interface JarvisRTCOptions {
  mode: 'chat' | 'code'
  probe: boolean
  signal: AbortSignal
  event(packet: any): void
  closed(message: string): void
}

const failed = 'Kunne ikke oprette liveopkaldet. Prøv igen.'
const lost = 'Forbindelsen til Jarvis blev afbrudt.'
const ended = 'Liveopkaldet sluttede.'

function release(stream: MediaStream) {
  for (const track of stream.getTracks()) {
    try { track.stop() } catch { /* frigiv også et afsluttet spor */ }
  }
  // track.stop() deaktiverer kun i RN. release() frigiver også mikrofonen.
  try { stream.release() } catch { /* allerede frigivet */ }
}

/** Én eksplicit valgt samtale. Kun SDP sendes til Jarvis. WebRTC bærer lyden. */
export async function openJarvisRTC(config: ApiConfig, options: JarvisRTCOptions): Promise<JarvisRTC> {
  const { signal, mode, probe } = options
  const foreground = () => AppState.currentState === 'active' && !signal.aborted
  if (!foreground()) throw new Error(ended)
  let url: URL
  try { url = new URL(config.apiBaseUrl) } catch { throw new Error(failed) }
  if (url.protocol !== 'https:' || url.username || url.password) throw new Error('Liveopkald kræver HTTPS.')
  const releaseAudio = reserveRtcAudio()
  const request = new AbortController()

  let peer: RTCPeerConnection | undefined
  let channel: ReturnType<RTCPeerConnection['createDataChannel']> | undefined
  let stream: MediaStream | undefined
  let microphone: MediaStreamTrack | undefined
  let sender: ReturnType<RTCPeerConnection['addTrack']> | undefined
  let output: MediaStreamTrack | undefined
  let subscription: ReturnType<typeof AppState.addEventListener> | undefined
  let stopAudio: (() => Promise<void>) | undefined
  let deadline: ReturnType<typeof setTimeout> | undefined
  let reconnect: ReturnType<typeof setTimeout> | undefined
  let silence: ReturnType<typeof setTimeout> | undefined
  let drain: ReturnType<typeof setTimeout> | undefined
  let cleanup: Promise<void> | undefined
  let started = false
  let resolve!: (rtc: JarvisRTC) => void
  let reject!: (error: Error) => void
  const ready = new Promise<JarvisRTC>((ok, fail) => { resolve = ok; reject = fail })

  function dispose() {
    clearTimeout(drain)
    drain = undefined
    const events = channel
    const pc = peer
    channel = undefined
    peer = undefined
    signal.removeEventListener('abort', abort)
    subscription?.remove()
    subscription = undefined
    try { events?.close() } catch { /* luk stadig peer */ }
    try { pc?.close() } catch { /* forbindelsen er allerede lukket */ }
  }
  function finish(message?: string, timedOut=false): Promise<void> {
    if (cleanup) {
      if (drain && (message || !foreground())) dispose()
      return cleanup
    }
    clearTimeout(deadline)
    clearTimeout(silence)
    clearTimeout(reconnect)
    request.abort()
    cleanup = Promise.resolve().then(async () => {
      try { await stopAudio?.() } catch { /* frigiv også ved native fejl */ }
      releaseAudio()
      if (!started) {
        const error=new Error(message ?? ended)
        if(timedOut)error.name='TimeoutError'
        reject(error)
      }
      else if (message) options.closed(message)
    })
    try { if (sender) peer?.removeTrack(sender) } catch { /* peer kan være lukket */ }
    if (stream) release(stream)
    try { if (output) output.enabled = false } catch { /* forbindelsen er lukket */ }
    if (started && channel?.readyState === 'open' && !message) {
      // Vent kun på slutkvitteringen i forgrunden. Mikrofon og lydfokus
      // frigives straks, også hvis den sidste hændelse går tabt.
      try {
        if (foreground()) drain = setTimeout(dispose, 15000)
        channel.send(JSON.stringify({ type: 'session.close' }))
        if (drain) return cleanup
      } catch { /* luk lokalt */ }
    }
    dispose()
    return cleanup
  }
  function abort() { void finish() }
  function fail() { void finish(started ? lost : failed) }

  function resumeOutput() {
    clearTimeout(silence)
    silence = undefined
    try { if (!cleanup && output) output.enabled = true } catch { fail() }
  }
  const rtc: JarvisRTC = {
    end: () => finish(),
    send(packet) {
      if (cleanup || !started) return
      if (channel?.readyState !== 'open') return fail()
      try { channel.send(JSON.stringify(packet)) } catch { fail() }
    },
    async mute(muted) {
      if (cleanup || !microphone) return
      try {
        if (microphone.readyState === 'ended') throw new Error(lost)
        microphone.enabled = !muted
      } catch {
        await finish(lost)
        throw new Error(lost)
      }
    },
    interrupt() {
      if (cleanup || silence) return
      // WebRTC har ingen lokal kø vi kan tømme. Kassér allerede afsendt
      // lyd, mens modellen får besked. Rør ikke ved en kørende Jarvis-opgave.
      try { if (output) output.enabled = false } catch { return fail() }
      silence = setTimeout(resumeOutput, 5000)
      rtc.send({
        type: 'session.instructions.append', delegation_id: null,
        content: 'Stop med at tale nu, og lyt til brugeren. Det gælder kun denne afbrydelse.',
      })
    },
  }

  function receive(data: string | ArrayBuffer | Blob) {
    try {
      const packet = JSON.parse(typeof data === 'string' ? data : new TextDecoder().decode(data as ArrayBuffer))
      if (cleanup) {
        if (drain && packet.type === 'session.closed') dispose()
        return
      }
      if (typeof packet?.type !== 'string') return fail()
      const first = !started && packet.type === 'session.started'
      if (first) {
        if (!foreground() || !microphone || microphone.readyState === 'ended') return fail()
        microphone.enabled = true
        started = true
        clearTimeout(deadline)
        resolve(rtc)
      }
      if (silence && packet.type === 'session.input_transcript.delta' && packet.client_event_id == null &&
          typeof packet.delta === 'string' && packet.delta.trim()) resumeOutput()
      options.event(packet)
      if (packet.type === 'session.closed') void finish(ended)
      else if (!started && (packet.type === 'error' || packet.type === 'transport.failed')) fail()
    } catch { fail() }
  }

  async function connect() {
    // Androids egen tilladelsesdialog kan kort sætte appen i baggrunden.
    const permission = await microphonePermission()
    if (!foreground() || cleanup) return abort()
    if (!permission.granted) return finish('Giv Jarvis adgang til mikrofonen for at ringe op.')
    subscription = AppState.addEventListener('change', state => {
      if (state !== 'active') void finish(ended)
    })
    deadline = setTimeout(() => void finish(failed,true), 30000)
    const { AudioSession, AndroidAudioTypePresets } = require('@livekit/react-native') as typeof import('@livekit/react-native')
    const native = require('@livekit/react-native-webrtc') as typeof import('@livekit/react-native-webrtc')
    await AudioSession.configureAudio({
      android: {
        preferredOutputList: ['bluetooth', 'headset', 'speaker', 'earpiece'],
        audioTypeOptions: AndroidAudioTypePresets.communication,
      },
      ios: { defaultOutput: 'speaker' },
    })
    if (cleanup) return
    const starting = AudioSession.startAudioSession()
    stopAudio = async () => {
      await starting.catch(() => {})
      await AudioSession.stopAudioSession()
    }
    await starting
    if (cleanup) return
    // Android reads the WebRTC audio constraints even though this RN version
    // only declares optional device selection and video fields.
    const audio: typeof speechInput & {deviceId?:string} = speechInput
    const input = await native.mediaDevices.getUserMedia({ audio, video: false })
    if (cleanup) return release(input)
    stream = input
    microphone = input.getAudioTracks()[0]
    if (!microphone) return fail()
    microphone.enabled = false
    microphone.addEventListener('ended', fail)
    const pc = peer = new native.RTCPeerConnection()
    sender = pc.addTrack(microphone, input)
    pc.addEventListener('track', ({ track }) => {
      if (!track || track.kind !== 'audio') return
      output = track
      track.enabled = !cleanup && !silence
    })
    pc.addEventListener('connectionstatechange', () => {
      if (cleanup) return
      clearTimeout(reconnect)
      if (pc.connectionState === 'failed' || pc.connectionState === 'closed') fail()
      else if (pc.connectionState === 'disconnected') reconnect = setTimeout(fail, 5000)
    })
    pc.addEventListener('error', fail)
    const events = channel = pc.createDataChannel('oai-events')
    events.addEventListener('message', ({ data }) => receive(data))
    events.addEventListener('close', () => cleanup ? dispose() : fail())
    events.addEventListener('error', fail)

    // POST starter sessionen. Ingen session.start og ingen trickle-ICE.
    const offer = await pc.createOffer()
    if (cleanup) return
    await pc.setLocalDescription(offer)
    if (cleanup) return
    async function exchange() {
      const sdp = pc.localDescription?.sdp
      if (!sdp) return fail()
      const result = await apiFetch<{sdp: string}>(config, '/voice/jarvis-live/call', {
        method: 'POST', body: { sdp, mode, probe }, signal: request.signal,
      })
      if (cleanup) return
      if (!result?.sdp?.trim()) return fail()
      await pc.setRemoteDescription({ type: 'answer', sdp: result.sdp })
    }
    function gathered() {
      if (cleanup || pc.iceGatheringState !== 'complete') return
      pc.removeEventListener('icegatheringstatechange', gathered)
      void exchange().catch(fail)
    }
    pc.addEventListener('icegatheringstatechange', gathered)
    gathered()
  }

  signal.addEventListener('abort', abort)
  void connect().catch(fail)
  return ready
}
