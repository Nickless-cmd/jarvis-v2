import { appleTouch, prepareAudio } from './iphoneVoice'
import { resumeSpeech } from './resumeSpeech'
import { createLiveDelegation } from '../../../mobile/src/lib/liveDelegation'
import { speechInput } from '../../../mobile/src/lib/speechLevel'
import { apiFetch, type ApiConfig } from './api'

export type LiveCallbacks = import('../../../mobile/src/lib/liveLink').Events
/** A single opt-in call. SDP is exchanged by Jarvis. No credentials in the
 * WebRTC channel, no native microphone capture until the user selects Live. */
export function openBrowserLive(config:ApiConfig, mode:'chat'|'code', h:LiveCallbacks, probe=false) {
  const request = new AbortController()
  let mic: MediaStreamTrack|undefined
  let pc:RTCPeerConnection|undefined, ch:RTCDataChannel|undefined
  const audio=new Audio()
  if(appleTouch())prepareAudio(audio)
  audio.autoplay=true
  let audioAttempt=0
  let startup:ReturnType<typeof setTimeout>|undefined
  const pending=resumeSpeech(config,'openai',h.audioBlocked)
  function enableAudio(){
    if(closed() || pending.retry() || !audio.srcObject)return
    const id=++audioAttempt
    const report=(blocked:boolean)=>{
      if(id!==audioAttempt || closed())return
      clearTimeout(startup)
      h.audioBlocked?.(blocked)
    }
    clearTimeout(startup)
    startup=setTimeout(()=>report(audio.paused),3000)
    try { void audio.play().then(()=>report(false),()=>report(true)) }
    catch { report(true) }
  }
  let ready=false, muted=false
  let timer:ReturnType<typeof setTimeout>|undefined
  let recover:ReturnType<typeof setTimeout>|undefined
  let duck:ReturnType<typeof setTimeout>|undefined
  const closed=()=>request.signal.aborted
  function stop(){
    if(closed())return
    request.abort()
    delegate.stop()
    clearTimeout(timer)
    clearTimeout(startup)
    clearTimeout(recover)
    clearTimeout(duck)
    mic?.stop()
    audio.pause()
    audio.srcObject=null
    if(ch?.readyState==='open'){
      try{ ch.send(JSON.stringify({type:'session.close'})) }catch{ /* already closed */ }
    }
    ch?.close()
    pc?.close()
  }
  function fail(message='Jarvis Live mistede forbindelsen. Prøv igen.',retryable=false){
    if(closed())return
    stop()
    if(retryable)h.failed(message,true)
    else h.failed(message)
  }
  function send(packet:object) {
    if(closed())return
    if(ch?.readyState!=='open')return fail()
    try { ch.send(JSON.stringify(packet)) } catch { fail() }
  }
  const delegate=createLiveDelegation({...h,failed:fail,
    receive:probe ? ()=>{} : h.receive,send:packet=>{if(!probe)send(packet)}})
  function mute(on:boolean){
    muted=on
    if(mic)mic.enabled=ready && !on && !closed()
  }
  function interrupt(){
    if(!ready || closed())return
    delegate.interrupt()
    audio.muted=true
    clearTimeout(duck)
    duck=setTimeout(()=>{audio.muted=false},5000)
    send({type:'session.instructions.append',delegation_id:null,content:'Stop med at tale nu og lyt.'})
  }
  async function connect(){
    const url=new URL(config.apiBaseUrl)
    if(url.protocol!=='https:' || url.username || url.password)throw Error()
    timer=setTimeout(()=>fail('Ingen forbindelse til OpenAI Live.',true),30000)
    const stream=await navigator.mediaDevices.getUserMedia({audio:speechInput,video:false})
    if(closed()){stream.getTracks().forEach(t=>t.stop());return}
    mic=stream.getAudioTracks()[0]
    if(!mic)throw Error()
    mic.enabled=false
    mic.addEventListener('ended',()=>fail('Mikrofonen blev afbrudt.'))
    const peer=pc=new RTCPeerConnection()
    peer.addTrack(mic,stream)
    peer.ontrack=({track})=>{
      if(closed() || track.kind!=='audio')return
      audio.srcObject=new MediaStream([track])
      enableAudio()
    }
    peer.onconnectionstatechange=()=>{
      clearTimeout(recover)
      if(peer.connectionState==='failed' || peer.connectionState==='closed')fail()
      if(peer.connectionState==='disconnected' && !closed())recover=setTimeout(()=>fail(),5000)
    }
    ch=peer.createDataChannel('oai-events')
    ch.onclose=ch.onerror=()=>fail()
    ch.onmessage=({data})=>{
      if(closed())return
      try{
        const packet=JSON.parse(data)
        if(packet.type==='session.started' && !ready){
          ready=true
          clearTimeout(timer)
          mute(muted)
          if(probe)timer=setTimeout(()=>fail('Lydprøven er afsluttet.'),26000)
        }
        if(!ready)return fail()
        if(packet.type==='session.input_transcript.delta'){
          if(muted)return
          if(packet.client_event_id==null && packet.delta?.trim()){
            clearTimeout(duck)
            audio.muted=false
          }
        }
        if(muted && packet.type==='session.delegation.created')return
        delegate.event(packet)
      }catch{fail()}
    }
    const offer=await peer.createOffer()
    if(closed())return
    await peer.setLocalDescription(offer)
    if(closed())return
    const answer=await apiFetch<{sdp:string}>(config,'/voice/jarvis-live/call',{
      method:'POST',timeoutMs:16000,signal:request.signal,body:{mode,probe,sdp:offer.sdp},
    })
    if(!closed())await peer.setRemoteDescription({sdp:answer.sdp,type:'answer'})
  }
  void connect().catch(()=>fail('Kunne ikke åbne Jarvis Live. Tjek mikrofon, ejeradgang og HTTPS.'))
  return {stop,mute,interrupt,enableAudio,resume:pending.resume}
}
