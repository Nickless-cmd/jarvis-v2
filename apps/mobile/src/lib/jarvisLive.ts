import { resumeSpeech } from './resumeSpeech'
import { createLiveDelegation } from './liveDelegation'
import type { JarvisRTC } from './jarvisRTC'
import type { LiveHandlers, Phase } from './speechEngine'
import type { ApiConfig } from './types'

// Only an authenticated Jarvis turn can invoke tools. A probe cannot reach
// the conversation sender, even if the model unexpectedly delegates.
export function jarvisLive(config: ApiConfig, mode: 'chat' | 'code', handlers: LiveHandlers, probe = false) {
  const controller = new AbortController()
  const { signal } = controller
  let rtc: JarvisRTC | undefined
  let muted = false
  let muting = false
  let phase: Phase = 'connecting'
  const queue: unknown[] = []
  function stop() {
    if (signal.aborted) return
    delegate.stop()
    queue.length = 0
    controller.abort()
  }
  function failed(reason: string,retryable=false) {
    if (signal.aborted) return
    stop()
    if(retryable)handlers.closed(reason,true)
    else handlers.closed(reason)
  }
  const delegate = createLiveDelegation({
    failed,
    state(next) {
      phase = next
      handlers.state(next)
    },
    caption(role, text) {
      if (role === 'user' && phase === 'speaking') handlers.interrupted?.()
      handlers.caption?.(role, text)
    },
    receive: probe ? (_, reply) => reply('', true) : handlers.receive,
    send(packet) { if (!probe) rtc?.send(packet) },
  })
  async function connect() {
    const {openJarvisRTC} = require('./jarvisRTC') as typeof import('./jarvisRTC')
    const opened = await openJarvisRTC(config, {
      mode, probe, signal, closed: failed,
      event(packet) {
        if (signal.aborted) return
        if (rtc) delegate.event(packet)
        else if (queue.length < 64) queue.push(packet)
        else failed('Kunne ikke starte Jarvis Live.')
      },
    })
    if (signal.aborted) return opened.end()
    rtc = opened
    for (const packet of queue.splice(0)) delegate.event(packet)
  }
  handlers.state('connecting')
  void connect().catch(err => failed(err instanceof Error && err.message.startsWith('Giv Jarvis adgang')
    ? 'Giv Jarvis adgang til mikrofonen, og prøv igen.' : 'Kunne ikke åbne Jarvis Live. Tjek forbindelsen, og prøv igen.',
    err instanceof Error && err.name==='TimeoutError'))
  return {
    stop,
    resume:(text:string,playback:AbortSignal) => resumeSpeech(config,'openai',text,playback),
    interrupt() {
      if (signal.aborted || phase !== 'speaking') return
      delegate.interrupt()
      rtc?.interrupt()
    },
    async toggleMute() {
      if (signal.aborted || !rtc || muting) return muted
      muting = true
      try {
        await rtc.mute(!muted)
        muted = !muted
      } catch { failed('Kunne ikke ændre mikrofonen. Opkaldet er lukket.') }
      finally { muting = false }
      return muted
    },
  }
}
