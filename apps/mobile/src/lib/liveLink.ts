// A conversation owns the Jarvis job. A replaceable WebRTC connection only
// owns the microphone and the right to speak the latest answer.
import { speechParts } from './speechText'
import type { createLiveDelegation } from './liveDelegation'

export type VoiceLine={role:'user'|'agent';text:string}
export function freshCaption(lines:VoiceLine[],caption:string){
  const role=caption.startsWith('Du · ')?'user':'agent'
  const text=caption.replace(/^(Du|Jarvis) · /,'').trim()
  const last=lines.slice().reverse().find(line=>line.role===role)
  return text && !last?.text.includes(text)?caption:''
}
type Reply=(piece:string,final:boolean)=>void
export type Events = Omit<Parameters<typeof createLiveDelegation>[0], 'send'|'failed'|'receive'> & {
  failed(reason:string,retryable?:boolean):void
  receive(text:string,reply:Reply,typed?:boolean):void
  lines?(items:VoiceLine[]):void
  hold?():void
  playback?():Pick<Port,'resume'|'enableAudio'>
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
  let output:Pick<Port,'resume'|'enableAudio'>|undefined
  function listenOnly(){
    if(!muted || paused || stopped || !active() || !h.playback)return
    output=h.playback()
    h.state('listening')
    void flush()
  }
  let intro:ReturnType<typeof setTimeout>|undefined
  let timer:ReturnType<typeof setTimeout>|undefined
  let generation=0, turn=0, vendorTurn=0, tries=0, since=0
  let stopped=false, paused=false, muted=false, ready=false, joined=false
  // A fresh provider session has no previous turn ID. Play only the
  // pending text through that same provider's synthesis endpoint.
  let pending=''
  let audio:AbortController|undefined
  let speaking=false
  let lines:VoiceLine[]=[]
  function append(role:VoiceLine['role'],text:string){
    if(!text.trim())return
    const prev=lines[lines.length-1]
    if(role==='agent' && prev?.role===role){
      lines=[...lines.slice(0,-1),{role,text:(prev.text+' '+text.trim()).slice(-63000)}]
    }else lines=[...lines.slice(-39),{role,text:text.trim()}]
    h.lines?.(lines)
  }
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
    output=undefined
    cancelAudio()
    clearTimeout(timer)
    clearTimeout(intro)
    const previous=port
    port=undefined
    previous?.stop()
  }
  function stop(){
    stopped=true
    lines=[]
    pending=''
    disconnect()
  }
  async function flush() {
    const player=ready?port:output
    if(!player || !active() || !pending || audio)return
    const text=pending
    pending=''
    const controller=audio=new AbortController()
    h.caption('agent',text)
    speaking=true
    h.state('speaking')
    try{
      for(const part of speechParts(text)){
        if(!active() || controller.signal.aborted)return
        await player.resume(part,controller.signal)
      }
    }catch{
      if(!controller.signal.aborted && active())h.notice('Svaret står i samtalen. Oplæsningen kunne ikke genoptages.')
    }finally{
      if(audio===controller){
        audio=undefined
        speaking=false
        if((ready || output) && active())h.state('listening')
        void flush()
      }
    }
  }
  function canSend(){
    return !probe && !paused && !stopped && ((ready && !!port) || !!output) && active()
  }
  function interrupt(){
    if(audio){pending='';cancelAudio()}
    else port?.interrupt()
  }
  function repeat(){
    const last=lines.slice().reverse().find(line=>line.role==='agent')
    if(!last || !canSend())return false
    clearTimeout(intro)
    interrupt()
    pending=last.text
    void flush()
    return true
  }
  function accept(text:string,reply?:Reply){
    const id=generation
    const own=++turn, packet=vendorTurn
    pending=''
    h.notice('')
    append('user',text)
    const deliver:Reply=(piece,final)=>{
      if(stopped || (!active() && !paused) || turn!==own)return
      append('agent',piece)
      if(reply && id===generation && packet===vendorTurn)reply(piece,final)
      else if(piece.trim()){
        // No replay of microphone frames, actions or already spoken text.
        pending=(pending+' '+piece.trim()).trim().slice(0,63000)
        void flush()
      }
    }
    if(reply)h.receive(text,deliver)
    else h.receive(text,deliver,true)
  }
  function write(raw:string){
    const text=raw.trim()
    if(!text || text.length>4000 || !canSend())return false
    clearTimeout(intro)
    interrupt()
    accept(text)
    return true
  }
  function connect() {
    if(stopped || paused || muted || !active())return
    const id=++generation
    const current=()=>id===generation && !stopped && active()
    function failed(reason:string,retryable=false){
      if(!current())return
      disconnect()
      if((!joined && (!retryable || tries>0)) || probe || /adgang til mikrofonen|ændre mikrofonen/i.test(reason)){
        stop()
        h.failed(reason)
        return
      }
      if(muted){
        listenOnly()
        h.notice('Mikrofonen er slukket. Tænd den for at forbinde igen.')
        return
      }
      if(since && Date.now()-since>30000)tries=0
      since=0
      // Cap retries. A longer outage waits for explicit user consent.
      if(tries>=5){
        if(h.hold){
          h.hold()
          h.notice('Forbindelsen blev afbrudt. Tryk på Fortsæt samtalen, når du har net igen.')
          return
        }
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
          if(joined || tries)h.notice(tries?'Forbundet igen. Gentag evt. ord sagt under udfaldet.':'')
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
        // A spoken control takes the provider's reply slot, but the
        // underlying Jarvis job keeps its turn and can finish via TTS.
        vendorTurn++
        const command=text.trim().toLowerCase().replace(/^jarvis[,.! ]+/,'').replace(/[.!?… ]+$/,'')
        if(/^(gentag (dit )?sidste svar|sig det igen|læs svaret op igen)$/.test(command) && repeat()){
          reply('',true)
          return
        }
        if(command==='sæt samtalen på pause' && h.hold){
          reply('',true)
          h.hold()
          return
        }
        // Speech Engine can send a short lead-in, then the full question
        // under a new ID. Only defer standalone conversational lead-ins.
        if (/^(?:(?:undskyld|hej|vent lige|jarvis)[,.! ]+)*jeg har (?:lige )?et (?:nyt |andet |lille )?spørgsmål[.!… ]*$/i.test(text.trim())) {
          intro=setTimeout(()=>{if(current() && !muted)accept(text,reply)},1600)
        } else accept(text,reply)
      },
    })
    if(!current()){next.stop();return}
    port=next
    flush()
  }
  connect()
  return {
    stop,
    interrupt, write, repeat,
    enableAudio(){(output??port)?.enableAudio?.()},
    pause(on:boolean){
      if(stopped || paused===on || probe)return
      paused=on
      if(on)disconnect()
      else {tries=0;if(muted)listenOnly();else connect()}
    },
    async mute(on:boolean){
      if(stopped || muted===on)return
      muted=on
      if(on)clearTimeout(intro)
      if(port)await port.mute(on)
      else if(!on){output=undefined;clearTimeout(timer);connect()}
    },
  }
}
