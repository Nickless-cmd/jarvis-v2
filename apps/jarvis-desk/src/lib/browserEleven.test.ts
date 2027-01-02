import {afterEach,expect,it,vi} from 'vitest'
import {openBrowserEleven} from './browserEleven'
import {apiFetch} from './api'
import {WebRTCConnection} from '@elevenlabs/client'

vi.mock('./api',()=>({apiFetch:vi.fn()}))
vi.mock('@elevenlabs/client',()=>({WebRTCConnection:{create:vi.fn()}}))

afterEach(()=>{vi.unstubAllGlobals();vi.resetAllMocks()})

async function call(probe=false){
  const frames:unknown[]=[]
  let socket!:Bridge
  class Bridge {
    readyState=1
    close=vi.fn()
    onopen!:()=>void
    onmessage!:(e:{data:string})=>void
    constructor(public url:URL){socket=this}
    send(data:string){frames.push(JSON.parse(data))}
    event(msg:object){this.onmessage({data:JSON.stringify(msg)})}
  }
  vi.stubGlobal('WebSocket',Bridge)
  const h={state:vi.fn(),receive:vi.fn(),failed:vi.fn(),caption:vi.fn(),audioBlocked:vi.fn()}
  const room={on:vi.fn(),canPlaybackAudio:false,startAudio:vi.fn(async()=>{room.canPlaybackAudio=true}),
    localParticipant:{isSpeaking:false,setMicrophoneEnabled:vi.fn(async()=>({track:{stop:vi.fn()}}))}}
  const session={getRoom:()=>room,conversationId:'bound',close:vi.fn(),onDisconnect:vi.fn(),onMessage:vi.fn(),
    onModeChange:vi.fn(),onOutgoingMessage:vi.fn(),setAudioVolume:vi.fn(),sendMessage:vi.fn(async()=>{})}
  vi.mocked(WebRTCConnection.create).mockResolvedValue(session as never)
  vi.mocked(apiFetch).mockResolvedValue({conversation_id:'bound',token:crypto.randomUUID(),ticket:'relay'})
  const link=openBrowserEleven({apiBaseUrl:'https://example.test',authToken:null},h,probe)
  await vi.waitFor(()=>expect(socket).toBeDefined())
  socket.onopen()
  expect(socket.url.href).toBe('wss://example.test/voice/engine/mobile')
  expect(frames).toEqual([{type:'bind',ticket:'relay'}])
  expect(WebRTCConnection.create).not.toHaveBeenCalled()
  socket.event({type:'bound'})
  socket.event({type:'ready'})
  await vi.waitFor(()=>expect(h.state).toHaveBeenCalledWith('listening'))
  return {h,room,session,link,frames,socket}
}

it('opens audio after a tap, accepts only the authenticated relay and closes both transports',async()=>{
  const {h,room,session,link,frames,socket}=await call()
  expect(h.audioBlocked).toHaveBeenCalledWith(true)
  link.enableAudio()
  await vi.waitFor(()=>expect(h.audioBlocked).toHaveBeenLastCalledWith(false))
  expect(room.startAudio).toHaveBeenCalledOnce()
  session.onMessage.mock.calls[0]![0]({type:'user_transcript'})
  expect(h.receive).not.toHaveBeenCalled()
  const msg={type:'turn',id:'1',text:'Hej'}
  socket.event(msg)
  socket.event(msg)
  expect(h.receive).toHaveBeenCalledOnce()
  h.receive.mock.calls[0]![1]('Goddag',true)
  expect(frames.at(-1)).toEqual({type:'answer',id:'1',text:'Goddag',final:true})
  link.stop()
  socket.event({...msg,id:'2'})
  expect(h.receive).toHaveBeenCalledOnce()
  expect(socket.close).toHaveBeenCalledOnce()
  expect(session.close).toHaveBeenCalledOnce()
})

it('keeps test calls out of chat and code',async()=>{
  const {socket,link,frames,h}=await call(true)
  socket.event({type:'turn',id:'probe',text:'Hej'})
  expect(h.receive).not.toHaveBeenCalled()
  expect(frames.at(-1)).toMatchObject({type:'answer',id:'probe',final:true})
  link.stop()
})

it('waits for the local speaker and only posts the latest revision',async()=>{
  const {socket,room,h,link}=await call()
  room.localParticipant.isSpeaking=true
  socket.event({type:'turn',id:'1',text:'Første gæt'})
  expect(h.receive).not.toHaveBeenCalled()
  room.localParticipant.isSpeaking=false
  socket.event({type:'turn',id:'2',text:'Hele spørgsmålet'})
  expect(h.receive).toHaveBeenCalledWith('Hele spørgsmålet',expect.any(Function))
  room.localParticipant.isSpeaking=true
  socket.event({type:'turn',id:'3',text:'Må ikke nå frem'})
  link.stop()
  expect(h.receive).toHaveBeenCalledOnce()
})
