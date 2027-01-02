import { afterEach, expect, it, vi } from 'vitest'
import { openBrowserLive } from './browserLive'
import { apiFetch } from './api'
vi.mock('./api',()=>({apiFetch:vi.fn()}))
const src={enabled:true,stop:vi.fn(),addEventListener:vi.fn()}
let events:RTCDataChannel
let incoming:(event:unknown)=>void
const close=vi.fn(),send=vi.fn(),play=vi.fn(async()=>{})
const cfg={apiBaseUrl:'https://example.test',authToken:crypto.randomUUID()}
function start(probe=false){
  vi.stubGlobal('Audio',class{play=play;pause=vi.fn()})
  vi.stubGlobal('RTCPeerConnection',class{
    close=close
    createOffer=async()=>({sdp:'offer'})
    setLocalDescription=vi.fn()
    setRemoteDescription=vi.fn()
    set ontrack(v:(event:unknown)=>void){incoming=v}
    addTrack=vi.fn()
    createDataChannel=()=>events={readyState:'open',close:vi.fn(),send} as unknown as RTCDataChannel
  })
  vi.stubGlobal('MediaStream',class{})
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>({getAudioTracks:()=>[src],getTracks:()=>[src]})}})
  vi.mocked(apiFetch).mockResolvedValue({sdp:'answer'})
  const receive=vi.fn(),failed=vi.fn(),audioBlocked=vi.fn()
  const call=openBrowserLive(cfg,'code',{failed,receive,state:vi.fn(),caption:vi.fn(),audioBlocked},probe)
  return {call,failed,receive,audioBlocked}
}
function emit(packet:object){events.onmessage!.call(events,{data:JSON.stringify(packet)} as MessageEvent)}
afterEach(()=>{vi.unstubAllGlobals();vi.clearAllMocks();Reflect.deleteProperty(navigator,'mediaDevices')})

it('only enables audio after startup and sends one real user transcript, even if replayed',async()=>{
  const {call,receive}=start()
  await vi.waitFor(()=>expect(apiFetch).toHaveBeenCalled())
  expect(src.enabled).toBe(false)
  expect(apiFetch).toHaveBeenCalledWith(cfg,'/voice/jarvis-live/call',expect.objectContaining({body:{mode:'code',probe:false,sdp:'offer'}}))
  incoming({track:{kind:'audio'}})
  expect(play).toHaveBeenCalled()
  emit({type:'session.started'})
  expect(src.enabled).toBe(true)
  emit({type:'session.input_transcript.delta',event_id:'one',start_ms:20,end_ms:300,delta:'Hej'})
  const request={type:'session.delegation.created',event_id:'two',delegation:{id:'d',target:'client'},offset_ms:340}
  emit(request);emit(request)
  await vi.waitFor(()=>expect(receive).toHaveBeenCalledTimes(1))
  expect(receive.mock.calls[0]![0]).toBe('Hej')
  receive.mock.calls[0]![1]('Goddag',true)
  expect(JSON.parse(send.mock.calls[0]![0])).toMatchObject({type:'session.commentary.append',content:'Goddag'})
  call.mute(true)
  expect(src.enabled).toBe(false)
  call.stop()
  expect(src.stop).toHaveBeenCalledTimes(1)
  expect(close).toHaveBeenCalled()
})
it('never delegates a microphone check to Jarvis or forwards speech after closing',async()=>{
  const {call,receive}=start(true)
  await vi.waitFor(()=>expect(apiFetch).toHaveBeenCalled())
  emit({type:'session.started'})
  emit({type:'session.input_transcript.delta',event_id:'one',start_ms:20,end_ms:300,delta:'Hej'})
  emit({type:'session.delegation.created',event_id:'two',delegation:{id:'d',target:'client'},offset_ms:340})
  await new Promise(resolve=>setTimeout(resolve,300))
  expect(receive).not.toHaveBeenCalled()
  expect(send).not.toHaveBeenCalled()
  call.stop()
})

it('allows a tap to enable a blocked remote track without reconnecting or sending a turn',async()=>{
  play.mockRejectedValueOnce(new DOMException('tap','NotAllowedError'))
  const {call,failed,receive,audioBlocked}=start()
  await vi.waitFor(()=>expect(apiFetch).toHaveBeenCalledOnce())
  incoming({track:{kind:'audio'}})
  emit({type:'session.started'})
  await vi.waitFor(()=>expect(audioBlocked).toHaveBeenCalledWith(true))
  call.enableAudio()
  await vi.waitFor(()=>expect(audioBlocked).toHaveBeenLastCalledWith(false))
  expect(apiFetch).toHaveBeenCalledOnce()
  expect(play).toHaveBeenCalledTimes(2)
  expect(failed).not.toHaveBeenCalled()
  expect(receive).not.toHaveBeenCalled()
  call.stop()
  call.enableAudio()
  expect(play).toHaveBeenCalledTimes(2)
})
