import { jarvisLive } from './jarvisLive'
import type { LiveProvider } from './voicePreferences'
import { speechEngine, type LiveHandlers } from './speechEngine'
import type { ApiConfig } from './types'

/** Same authenticated relay and WebRTC as a call, with no route to the chat sender. */
export function liveCheck(config:ApiConfig, code:boolean, controller:AbortController,
  status:(text:string)=>void, provider: LiveProvider = 'jesper'): Promise<string> {
  const gpt = provider === 'jarvis'
  const name = gpt ? 'Jarvis Live' : 'Jesper'
  const { signal } = controller
  return new Promise(resolve => {
    let count = 0
    let interrupted = false
    let answeredAgain = false
    let heard = false
    let ended = false
    let talkTimer: ReturnType<typeof setTimeout> | undefined
    let session: ReturnType<typeof speechEngine> | undefined
    const cancel = () => finish('')
    const complete = () => finish(interrupted && answeredAgain && !gpt
      ? 'Afbrydelse og svar modtaget fra Jesper.' : 'Liveprøve gennemført med ' + name + '.')
    function finish(message:string) {
      if (ended) return
      ended = true
      clearTimeout(limit)
      clearTimeout(talkTimer)
      signal.removeEventListener('abort',cancel)
      session?.stop()
      resolve(message)
    }
    const limit = setTimeout(() => {
      if (heard) complete()
      else finish(count ? 'Jeg hørte dig, men stemmen svarede ikke.' : 'Ingen tale modtaget. Prøv igen.')
    }, 26000)
    if (signal.aborted) return cancel()
    signal.addEventListener('abort',cancel)
    let userSpeaking = false
    const handlers: LiveHandlers = {
      caption(role) {
        if (role === 'agent') { userSpeaking = false; return }
        if (!userSpeaking) count++
        userSpeaking = true
        clearTimeout(talkTimer)
        status('Tale modtaget · venter på ' + name + '…')
      },
      interrupted() { if (heard) interrupted = true },
      state(phase) {
        if (phase === 'connecting') status('Opretter liveforbindelse…')
        if (phase === 'listening' && !count) status(name + ' lytter · sig »hej Jarvis«')
        if (phase === 'speaking' && count) {
          heard = true
          if (count > 1) answeredAgain = true
          status(name + (count === 1 ? ' taler · afbryd med »vent lige«' : ' svarer igen…'))
          clearTimeout(talkTimer)
        }
        if (phase === 'listening' && heard && !userSpeaking) {
          clearTimeout(talkTimer)
          talkTimer = setTimeout(complete, 2400)
        }
      },
      receive(_text,reply) {
        count++
        clearTimeout(talkTimer)
        status('Tale modtaget · venter på Jesper…')
        reply(count > 1 ? 'Selvfølgelig. Jeg lytter.' :
          'Jeg hører dig i ' + (code ? 'kodevisningen' : 'chatten') +
          '. Du kan afbryde mig, mens jeg taler, ved at sige vent lige. Så giver jeg dig ordet.', true)
      },
      closed:finish,
    }
    session = gpt ? jarvisLive(config, code ? 'code' : 'chat', handlers, true) : speechEngine(config,handlers)
  })
}
