// A conversation owns the Jarvis job. A replaceable WebRTC connection only
// owns the microphone and the right to speak the latest answer.
import { speechParts } from './speechText'
import type { createLiveDelegation } from './liveDelegation'

export type Events = Omit<Parameters<typeof createLiveDelegation>[0], 'send'> & {
  audioBlocked?(blocked:boolean):void
  corrected?(before:string,after:string):void
}
type Port = {
  stop():void
  interrupt():void
  mute(value:boolean):void | Promise<void>
  enableAudio?():void
  resume(text:string,signal:AbortSignal):Promise<void>
}

export function keepLive(open:(events:Events)=>Port, h:Events & {notice(message:string):void},
                         active:()=>boolean, probe=false) {
  let port:Port|undefined
  let intro:ReturnType<typeof setTimeout>|undefined
  let timer:ReturnType<typeof setTimeout>|undefined
  let generation=0, turn=0, tries=0, since=0
  let stopped=false, paused=false, muted=false, ready=false, joined=false
  // A fresh provider session has no previous turn ID. Play only the
  // pending text through that same provider's synthesis endpoint.
  let pending=''
  let audio:AbortController|undefined
  let speaking=false
  function cancelAudio(){
    const controller=audio
    audio=undefined
    controller?.abort()
    if(speaking && !stopped && active())h.state('listening')
    speaking=false
  }
  function disconnect() {
    generation++
    ready=false
    cancelAudio()
    clearTimeout(timer)
    clearTimeout(intro)
    const previous=port
    port=undefined
    previous?.stop()
  }
  function stop(){
    stopped=true
    pending=''
    disconnect()
  }
  async function flush() {
    if(!ready || !port || !active() || !pending || audio)return
    const text=pending
    pending=''
    const controller=audio=new AbortController()
    h.caption('agent',text)
    speaking=true
    h.state('speaking')
    try{
      for(const part of speechParts(text)){
        if(!active() || controller.signal.aborted || !port)return
        await port.resume(part,controller.signal)
      }
    }catch{
      if(!controller.signal.aborted && active())h.notice('Svaret står i samtalen. Oplæsningen kunne ikke genoptages.')
    }finally{
      if(audio===controller){
        audio=undefined
        speaking=false
        if(ready && active())h.state('listening')
        void flush()
      }
    }
  }
  function connect() {
    if(stopped || paused || muted || !active())return
    const id=++generation
    const current=()=>id===generation && !stopped && active()
    function failed(reason:string){
      if(!current())return
      disconnect()
      if(!joined || probe || /adgang til mikrofonen|ændre mikrofonen/i.test(reason)){
        stop()
        h.failed(reason)
        return
      }
      if(muted){h.notice('Mikrofonen er slukket. Tænd den for at forbinde igen.');return}
      if(since && Date.now()-since>30000)tries=0
      since=0
      // Cap retries. A longer outage waits for explicit user consent.
      if(tries>=5){
        stop()
        h.failed('Kunne ikke genoprette lyden. Arbejdet fortsætter i samtalen.')
        return
      }
      h.state('connecting')
      h.notice('Forbinder igen …')
      timer=setTimeout(connect,Math.min(8000,1000 * 2**tries++))
    }
    h.state('connecting')
    const next=open({
      failed,
      state(phase){
        if(!current())return
        if(phase!=='connecting' && !ready){
          if(joined)h.notice(tries?'Forbundet igen. Gentag evt. ord sagt under udfaldet.':'')
          ready=joined=true
          since=Date.now()
          flush()
        }
        if(current() && !speaking)h.state(phase)
      },
      caption(role,text){
        if(!current())return
        if(role==='user')cancelAudio()
        h.caption(role,text)
      },
      corrected(before,after){if(current())h.corrected?.(before,after)},
      audioBlocked(value){if(current())h.audioBlocked?.(value)},
      receive(text,reply){
        if(probe || !current() || muted || !text.trim() || /^[.,?!…\s]+$/.test(text))return
        cancelAudio()
        clearTimeout(intro)
        // Speech Engine can send a short lead-in, then the full question
        // under a new ID. Only defer standalone conversational lead-ins.
        if (/^(?:(?:undskyld|hej|vent lige|jarvis)[,.! ]+)*jeg har (?:lige )?et (?:nyt |andet |lille )?spørgsmål[.!… ]*$/i.test(text.trim())) {
          intro=setTimeout(()=>{if(current() && !muted)accept(text,reply)},1600)
        } else accept(text,reply)
      },
    })
    function accept(text:string,reply:(text:string,final:boolean)=>void){
      const own=++turn
      pending=''
      h.notice('')
      h.receive(text,(piece,final)=>{
        if(stopped || !active() || turn!==own)return
        if(id===generation)reply(piece,final)
        else {
          // No replay of microphone frames, actions or already spoken text.
          pending=(pending+piece).slice(0,63000)
          flush()
        }
      })
    }
    if(!current()){next.stop();return}
    port=next
    flush()
  }
  connect()
  return {
    stop,
    interrupt(){if(audio)cancelAudio();else port?.interrupt()},
    enableAudio(){port?.enableAudio?.()},
    pause(on:boolean){
      if(stopped || paused===on || probe)return
      paused=on
      if(on)disconnect()
      else {tries=0;connect()}
    },
    async mute(on:boolean){
      if(stopped || muted===on)return
      muted=on
      if(on)clearTimeout(intro)
      if(port)await port.mute(on)
      else if(!on){clearTimeout(timer);connect()}
    },
  }
}
