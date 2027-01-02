import { resumeSpeech } from './resumeSpeech'
import { speechInput } from '../../../mobile/src/lib/speechLevel'
import type { WebRTCConnection } from '@elevenlabs/client'
import { apiFetch, type ApiConfig } from './api'
import type { LiveCallbacks } from './browserLive'

type Offer={token:string;conversation_id:string;ticket:string}
type Turn={id:string;text:string}

/** The one-use relay ticket never goes to the provider. Only turns accepted
 * by Jarvis' authenticated Speech Engine relay may reach the chat sender. */
export function openBrowserEleven(config:ApiConfig, h:LiveCallbacks, probe=false) {
  const request=new AbortController()
  const playback=resumeSpeech(config,'elevenlabs',h.audioBlocked)
  let rtc:WebRTCConnection|undefined, socket:WebSocket|undefined
  let bound=false, ready=false, connected=false, muted=false, speaking=false, duck=false
  let current='', pending:Turn|undefined
  let keep:ReturnType<typeof setInterval>|undefined
  const seen=new Set<string>()
  let context:AudioContext|undefined
  let meter:ReturnType<typeof setInterval>|undefined
  let settle:ReturnType<typeof setTimeout>|undefined
  let lastVoice=-Infinity
  function measure(track:MediaStreamTrack){
    // A provider can finish a sentence while the actual microphone is
    // still active. Sample the published track only. Never open another mic.
    if(!track || typeof AudioContext==='undefined')return
    try{
      context=new AudioContext()
      const analyser=context.createAnalyser()
      analyser.fftSize=2048
      context.createMediaStreamSource(new MediaStream([track])).connect(analyser)
      const samples=new Float32Array(analyser.fftSize)
      meter=setInterval(()=>{
        if(muted || closed() || context?.state!=='running')return
        analyser.getFloatTimeDomainData(samples)
        let sum=0
        for(const v of samples)sum+=v*v
        if(sum/samples.length>0.0004)lastVoice=performance.now()
      },60)
    }catch{ /* LiveKit still supplies the local speaker state. */ }
  }
  const closed=()=>request.signal.aborted
  const deadline=setTimeout(()=>fail(undefined,true),30000)
  let timer:ReturnType<typeof setTimeout>|undefined
  function stop(){
    if(closed())return
    request.abort()
    clearTimeout(deadline)
    clearTimeout(timer)
    clearInterval(keep)
    clearTimeout(settle)
    clearInterval(meter)
    void context?.close().catch(()=>{})
    socket?.close()
    try{rtc?.close()}catch{ /* already disconnected */ }
    pending=undefined
    seen.clear()
  }
  function fail(message='ElevenLabs mistede forbindelsen.',retryable=false){
    if(closed())return
    stop()
    if(retryable)h.failed(message,true)
    else h.failed(message)
  }
  function send(packet:object){
    if(closed())return
    try{
      if(socket?.readyState!==1)return fail()
      socket.send(JSON.stringify(packet))
    }catch{fail()}
  }
  let size=0
  function answer(id:string, text:string, final:boolean){
    if(size+text.length>63000){
      text=text.slice(0,63000-size).replace(/[\uD800-\uDBFF]$/,'')+' Resten kan du læse i samtalen.'
      final=true
    }
    size+=text.length
    const action={type:'answer',id}
    while(text.length>4096){
      const cut=/[\uD800-\uDBFF]/.test(text[4095]!)?4095:4096
      send({...action,text:text.slice(0,cut),final:false})
      text=text.slice(cut)
    }
    if(text || final)send({...action,text,final})
  }
  function state(){
    if(!closed() && connected)h.state(speaking?'speaking':current?'thinking':'listening')
  }
  function turn(msg:Turn){
    if(!msg.id || !msg.text?.trim() || seen.has(msg.id) || !connected || closed())return
    seen.add(msg.id)
    current=msg.id
    size=0
    const reply=(text:string,final:boolean)=>{
      if(closed() || current!==msg.id)return
      answer(msg.id,text,final)
      if(final){current='';state()}
    }
    if(muted)return reply('',true)
    h.caption('user',msg.text)
    state()
    clearTimeout(settle)
    settle=undefined
    if(probe)return reply('Jeg hører dig. Du kan afbryde mig når som helst, også midt i en sætning.',true)
    const start=performance.now()
    let lastActive=-Infinity
    function accept(){
      if(closed() || current!==msg.id)return
      const now=performance.now()
      settle=undefined
      if(muted)return reply('',true)
      if(now-start>12000){
        h.caption('agent','Der er stadig lyd på mikrofonen. Gentag gerne spørgsmålet.')
        return reply('',true)
      }
      if(rtc?.getRoom().localParticipant.isSpeaking || now-lastVoice<320)lastActive=now
      if(now-lastActive<1000){
        settle=setTimeout(accept,80)
        return
      }
      h.receive(msg.text,reply)
    }
    accept()
  }
  function activate(){
    if(closed() || !rtc || !ready || connected)return
    connected=true
    clearTimeout(deadline)
    if(probe)timer=setTimeout(()=>fail('Lydprøven er afsluttet.'),26000)
    else keep=setInterval(()=>{
      // Keep the foreground conversation open without inventing a transcript.
      if(!closed() && !document.hidden && !speaking)activity()
    },20000)
    state()
    if(pending)turn(pending)
    pending=undefined
  }
  function restore(){
    if(duck){rtc?.setAudioVolume(1);duck=false}
  }
  function activity(){
    void rtc?.sendMessage({type:'user_activity'}).catch(()=>fail())
  }
  async function connect(offer:Offer){
    const {WebRTCConnection}=await import('@elevenlabs/client')
    if(closed())return
    // Do not start capture on SignalConnected. Check the conversation ID and
    // cancellation before publishing audio, just like the native transport.
    const session=await WebRTCConnection.create({
      conversationToken:offer.token,connectionType:'webrtc',textOnly:true,
    })
    if(closed() || session.conversationId!==offer.conversation_id){
      session.close()
      return fail()
    }
    rtc=session
    const room=session.getRoom()
    const playback=()=>{if(!closed())h.audioBlocked?.(!room.canPlaybackAudio)}
    room.on('audioPlaybackChanged',playback)
    session.onDisconnect(()=>fail())
    session.onOutgoingMessage(()=>{})
    session.onModeChange(mode=>{
      if(closed())return
      speaking=mode==='speaking'
      if(!speaking)restore()
      state()
    })
    session.onMessage(e=>{
      if(closed())return
      if(e.type==='ping')void session.sendMessage({type:'pong',event_id:e.ping_event.event_id}).catch(()=>fail())
      if(e.type==='interruption'){restore();speaking=false;state()}
      if(e.type==='user_transcript'){
        const words=e.user_transcription_event?.user_transcript
        if(typeof words==='string' && /[\p{L}\p{N}]/u.test(words))h.caption('user',words)
      }
      if(e.type==='agent_response')h.caption('agent',e.agent_response_event.agent_response)
      if(e.type==='agent_response_correction')h.caption('agent',e.agent_response_correction_event.corrected_agent_response)
      if(e.type==='error')fail()
    })
    if(closed())return
    const publication=await room.localParticipant.setMicrophoneEnabled(true,speechInput)
    if(closed()){publication?.track?.stop();return}
    if(!publication?.track)return fail()
    measure(publication.track.mediaStreamTrack)
    if(muted)await publication.track.mute()
    playback()
    activate()
  }
  async function start(){
    const url=new URL('/voice/engine/mobile',config.apiBaseUrl)
    if(url.protocol!=='https:' || url.username || url.password)throw Error()
    url.protocol='wss:'
    const offer=await apiFetch<Offer>(config,'/voice/engine/token',{
      method:'POST',body:{},signal:request.signal,timeoutMs:12000})
    if(closed())return
    if(!offer?.ticket || !offer.token || !offer.conversation_id)throw Error()
    const ws=socket=new WebSocket(url)
    ws.onerror=ws.onclose=()=>fail()
    ws.onopen=()=>send({type:'bind',ticket:offer.ticket})
    ws.onmessage=e=>{
      if(closed())return
      try{
        const msg=JSON.parse(e.data)
        if(msg.type==='ping')send({type:'pong'})
        else if(msg.type==='bound' && !bound){
          bound=true
          void connect(offer).catch(()=>fail('Kunne ikke starte ElevenLabs. Tjek mikrofonen.'))
        }else if(msg.type==='ready' && bound){ready=true;activate()}
        else if(msg.type==='turn' && ready && typeof msg.text==='string' && typeof msg.id==='string'){
          if(!connected)pending=msg
          else turn(msg)
        }else if(msg.type==='error')fail()
      }catch{fail()}
    }
  }
  void start().catch(()=>fail('Kunne ikke åbne ElevenLabs. Tjek ejeradgang og HTTPS.'))
  return {
    stop,
    mute(on:boolean){
      muted=on
      if(on){
        if(settle && current){
          clearTimeout(settle)
          settle=undefined
          answer(current,'',true)
          current=''
          state()
        }
        lastVoice=-Infinity
      }
      if(connected)void rtc?.input.setMuted(on).catch(()=>fail('Kunne ikke ændre mikrofonen. Opkaldet er lukket.'))
    },
    resume:playback.resume,
    enableAudio(){
      if(playback.retry())return
      restore()
      const room=rtc?.getRoom()
      if(room)void room.startAudio().then(()=>{
        if(!closed())h.audioBlocked?.(!room.canPlaybackAudio)
      },()=>{if(!closed())h.audioBlocked?.(true)})
    },
    interrupt(){
      if(!rtc || !speaking || closed())return
      duck=true
      rtc.setAudioVolume(0)
      activity()
      speaking=false
      state()
    },
  }
}
