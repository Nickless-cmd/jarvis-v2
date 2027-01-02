import { openBrowserEleven } from '../lib/browserEleven'
vi.mock('../lib/browserEleven',()=>({openBrowserEleven:vi.fn()}))
import { openBrowserLive } from '../lib/browserLive'
vi.mock('../lib/browserLive',()=>({openBrowserLive:vi.fn()}))
import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { useVoiceConversation } from './useVoiceConversation'
import * as api from '../lib/api'

vi.mock('../lib/api', () => ({apiFetch:vi.fn(), transcribeAudio:vi.fn(), synthesizeTts:vi.fn()}))
const config = {apiBaseUrl:'https://example.test',authToken:crypto.randomUUID()}
const stop = vi.fn()
const speak = vi.fn()
const start = vi.fn()
class Recorder {
  state='inactive'
  ondataavailable?: (e:{data:Blob})=>void
  onstop?: ()=>void
  start(){ start(); this.state='recording' }
  stop(){this.state='inactive'; this.ondataavailable?.({data:new Blob(['voice'])});this.onstop?.()}
}
const send = vi.fn((_text:string, accepted:(run:string,session:string)=>void)=>accepted('own','one'))
const initial = {sessionId:'one',turnSession:'one',runId:'old',status:'idle',blocks:[],sendMessage:send,
  workingStep:null as string|null,blocked:false}
beforeEach(()=>{
  vi.clearAllMocks()
  vi.stubGlobal('MediaRecorder',Recorder)
  vi.stubGlobal('SpeechSynthesisUtterance',class { constructor(public text:string){} })
  vi.stubGlobal('speechSynthesis',{speak,cancel:vi.fn()})
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>({getTracks:()=>[{stop}]})}})
  vi.mocked(api.transcribeAudio).mockResolvedValue({status:'ok',text:'Første spørgsmål'})
  vi.mocked(api.synthesizeTts).mockRejectedValue(new Error())
})
afterEach(()=>{ vi.unstubAllGlobals(); Reflect.deleteProperty(navigator,'mediaDevices') })

it('keeps the original job, accepts speech during work and delivers the result once',async()=>{
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
  act(()=>result.current.enter())
  await waitFor(()=>expect(result.current.state).toBe('listening'))
  await act(async()=>result.current.stopListening())
  expect(send).toHaveBeenCalledTimes(1)
  const running={...initial,status:'working',runId:'own',workingStep:'Læser fil'}
  rerender(running)
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(2))
  vi.mocked(api.transcribeAudio).mockResolvedValue({status:'ok',text:'Hvad med i går?'})
  let resolve!: (value:unknown)=>void
  vi.mocked(api.apiFetch).mockReturnValueOnce(new Promise(r=>{resolve=r}))
  await act(async()=>result.current.stopListening())
  expect(api.apiFetch).toHaveBeenCalledWith(config,'/chat/voice/reply',expect.objectContaining({
    method:'POST',body:{session_id:'one',run_id:'own',message:'Hvad med i går?'},
  }))
  const done={...running,status:'done',blocks:[{type:'thinking',thinking:'privat'},{type:'text',text:'Opslag klart.'}]} as unknown as typeof initial
  rerender(done)
  expect(speak).not.toHaveBeenCalled()
  await act(async()=>resolve({session_id:'one',run_id:'own',text:'Det var i går.'}))
  expect(speak.mock.calls[0]?.[0].text).toBe('Det var i går.')
  await act(async()=>speak.mock.calls[0]?.[0].onend())
  rerender({...done})
  expect(speak.mock.calls.map(c=>c[0].text)).toEqual(['Det var i går.','Opslag klart.'])
  expect(send).toHaveBeenCalledTimes(1)
  act(()=>result.current.exit())
})
it('discards the microphone on exit and ignores foreign or late speech',async()=>{
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
  act(()=>result.current.enter())
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(1))
  rerender({...initial,sessionId:'two'})
  expect(result.current.active).toBe(false)
  expect(stop).toHaveBeenCalled()
  expect(api.transcribeAudio).not.toHaveBeenCalled()
  expect(send).not.toHaveBeenCalled()
  expect(speak).not.toHaveBeenCalled()
})

it('pauses the microphone on approval and drops answers after switching accounts',async()=>{
  const {result,rerender}=renderHook(o=>useVoiceConversation({...config,authToken:o.token},o),
    {initialProps:{...initial,token:'a'}})
  act(()=>result.current.enter())
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(1))
  rerender({...initial,blocked:true,token:'a'})
  expect(stop).toHaveBeenCalled()
  expect(api.transcribeAudio).not.toHaveBeenCalled()
  rerender({...initial,token:'a'})
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(2))
  let finish!:(v:{status:string;text:string})=>void
  vi.mocked(api.transcribeAudio).mockReturnValueOnce(new Promise(r=>{finish=r}))
  await act(async()=>result.current.stopListening())
  rerender({...initial,token:'b'})
  await act(async()=>finish({status:'ok',text:'Send ikke dette'}))
  expect(send).not.toHaveBeenCalled()
  expect(speak).not.toHaveBeenCalled()
  expect(result.current.active).toBe(false)
})

it('stops local capture before provider selection and never reroutes a mismatched transcript',async()=>{
  const {result}=renderHook(()=>useVoiceConversation(config,initial))
  act(()=>result.current.enter())
  await waitFor(()=>expect(result.current.state).toBe('listening'))
  act(()=>result.current.select())
  expect(stop).toHaveBeenCalledOnce()
  expect(api.transcribeAudio).not.toHaveBeenCalled()
  vi.mocked(api.transcribeAudio).mockResolvedValueOnce({status:'ok',text:'Send ikke',provider:'local'})
  act(()=>result.current.choose('openai'))
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(2))
  await act(async()=>result.current.stopListening())
  expect(vi.mocked(api.transcribeAudio).mock.calls[0]?.[3]).toBe('openai')
  expect(send).not.toHaveBeenCalled()
  expect(result.current.problem).toMatch(/Talegenkendelsen/)
  act(()=>result.current.exit())
})

it('uses only the selected ElevenLabs voice and the actual transcript label',async()=>{
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
  act(()=>result.current.enter())
  await waitFor(()=>expect(result.current.state).toBe('listening'))
  act(()=>result.current.select())
  act(()=>result.current.choose('elevenlabs'))
  await waitFor(()=>expect(start).toHaveBeenCalledTimes(2))
  vi.mocked(api.transcribeAudio).mockResolvedValueOnce({status:'ok',text:'Hej',provider:'elevenlabs'})
  await act(async()=>result.current.stopListening())
  expect(result.current.heardBy).toBe('elevenlabs')
  rerender({...initial,status:'done',runId:'own',blocks:[{type:'text',text:'Hej igen.'}] as never[]})
  await waitFor(()=>expect(api.synthesizeTts).toHaveBeenCalled())
  expect(vi.mocked(api.synthesizeTts).mock.calls[0]?.[2]?.provider).toBe('elevenlabs')
  expect(speak).not.toHaveBeenCalled()
  act(()=>result.current.exit())
})

it('keeps the active Code job across live questions and stops on a session change',async()=>{
  const rtc={mute:vi.fn(),stop:vi.fn(),interrupt:vi.fn(),enableAudio:vi.fn(),resume:vi.fn()}
  vi.mocked(openBrowserLive).mockReturnValueOnce(rtc)
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,{...o,scope:'code'}),{initialProps:initial})
  act(()=>result.current.enter())
  await waitFor(()=>expect(result.current.state).toBe('listening'))
  expect(openBrowserLive).not.toHaveBeenCalled()
  act(()=>result.current.select())
  act(()=>result.current.choose('live'))
  const [,scope,h,probe]=vi.mocked(openBrowserLive).mock.calls[0]!
  expect([scope,probe]).toEqual(['code',false])
  const first=vi.fn(),another=vi.fn()
  await act(async()=>h.receive('Slå op',first))
  const work={...initial,status:'working',runId:'own',workingStep:'Undersøger'}
  rerender(work)
  vi.mocked(api.apiFetch).mockResolvedValueOnce({session_id:'one',run_id:'own',text:'Først i morgen.'})
  await act(async()=>h.receive('Hvornår?',another))
  expect(another).toHaveBeenCalledWith('Først i morgen.',false)
  rerender({...work,blocked:true})
  expect(rtc.mute).toHaveBeenCalledWith(true)
  act(()=>h.receive('Ignorer',vi.fn()))
  rerender({...work,status:'done',blocks:[{type:'text',text:'Så er den klar.'}] as never[]})
  expect(another).toHaveBeenLastCalledWith('Så er den klar.',true)
  expect(first).not.toHaveBeenCalled()
  expect(send).toHaveBeenCalledOnce()
  expect(api.apiFetch).toHaveBeenCalledOnce()
  expect(api.transcribeAudio).not.toHaveBeenCalled()
  expect(api.synthesizeTts).not.toHaveBeenCalled()
  rerender({...initial,sessionId:'two'})
  expect(rtc.stop).toHaveBeenCalledOnce()
  act(()=>h.receive('Lukket',vi.fn()))
  expect(send).toHaveBeenCalledOnce()
})

it('unlocks iPhone output on entry and reuses the same blocked MP3 without resending or opening the mic',async()=>{
  const session={type:'auto'}
  const play=vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new DOMException('tap','NotAllowedError')).mockResolvedValue(undefined)
  const pause=vi.fn(),revoke=vi.fn()
  let player!:HTMLAudioElement
  const ua=vi.spyOn(navigator,'userAgent','get').mockReturnValue('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) AppleWebKit/605.1')
  Object.defineProperty(navigator,'audioSession',{value:session,configurable:true})
  const make=vi.fn(()=>'blob:reply')
  vi.stubGlobal('URL',Object.assign(class extends URL {},{createObjectURL:make,revokeObjectURL:revoke}))
  vi.stubGlobal('Audio',class {
    play=play; pause=pause; setAttribute=vi.fn();removeAttribute=vi.fn();load=vi.fn()
    constructor(){player=this as unknown as HTMLAudioElement}
  })
  try{
    vi.mocked(api.synthesizeTts).mockResolvedValueOnce({provider:'elevenlabs',blob:new Blob(['ok'],{type:'audio/mpeg'})})
    const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
    act(()=>result.current.enter())
    expect(play).toHaveBeenCalledTimes(1)
    await waitFor(()=>expect(start).toHaveBeenCalledOnce())
    await act(async()=>result.current.stopListening())
    rerender({...initial,status:'done',runId:'own',blocks:[{type:'text',text:'Færdig.'}] as never[]})
    await waitFor(()=>expect(result.current.needsAudio).toBe(true))
    expect(session.type).toBe('playback')
    expect(start).toHaveBeenCalledOnce()
    expect(player.src).toBe('blob:reply')
    await act(async()=>result.current.enableAudio())
    expect(play).toHaveBeenCalledTimes(3)
    expect(make).toHaveBeenCalledTimes(1)
    expect(result.current.needsAudio).toBe(false)
    expect(api.synthesizeTts).toHaveBeenCalledOnce()
    expect(send).toHaveBeenCalledOnce()
    act(()=>player.onended?.(new Event('ended')))
    await waitFor(()=>expect(start).toHaveBeenCalledTimes(2))
    expect(revoke).toHaveBeenCalledWith('blob:reply')
    act(()=>result.current.exit())
    expect(session.type).toBe('auto')
  }finally{ua.mockRestore();vi.restoreAllMocks();Reflect.deleteProperty(navigator,'audioSession')}
})

it('remembers only the selected account’s live service and resumes pending work without reposting',async()=>{
  const rtc={mute:vi.fn(),stop:vi.fn(),interrupt:vi.fn(),enableAudio:vi.fn(),resume:vi.fn()}
  vi.mocked(openBrowserEleven).mockReturnValue(rtc)
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:{...initial,account:'A'}})
  act(()=>result.current.enter())
  act(()=>result.current.select())
  act(()=>result.current.choose('jesper'))
  const h=vi.mocked(openBrowserEleven).mock.calls[0]![1]
  await act(async()=>{h.state('listening');h.receive('Slå op',vi.fn())})
  act(()=>result.current.pause())
  expect(rtc.stop).toHaveBeenCalledOnce()
  rerender({...initial,account:'A',status:'done',runId:'own',blocks:[{type:'text',text:'Fandt den.'}] as never[]})
  expect(rtc.resume).not.toHaveBeenCalled()
  act(()=>result.current.pause())
  act(()=>vi.mocked(openBrowserEleven).mock.calls[1]![1].state('listening'))
  expect(rtc.resume).toHaveBeenCalledWith('Fandt den.',expect.any(AbortSignal))
  expect(send).toHaveBeenCalledOnce()
  act(()=>result.current.exit())
  act(()=>result.current.enter())
  expect(result.current.profile).toBe('jesper')
  rerender({...initial,account:'B'})
  expect(result.current.active).toBe(false)
  act(()=>result.current.enter())
  expect(result.current.profile).toBe('local')
  act(()=>result.current.exit())
})

it('routes speech during acknowledgement through the existing job exactly once',async()=>{
  const rtc={mute:vi.fn(),stop:vi.fn(),interrupt:vi.fn(),enableAudio:vi.fn(),resume:vi.fn()}
  vi.mocked(openBrowserLive).mockReturnValue(rtc)
  const post=vi.fn()
  const {result}=renderHook(()=>useVoiceConversation(config,{...initial,sendMessage:post}))
  act(()=>result.current.enter())
  act(()=>result.current.select())
  act(()=>result.current.choose('live'))
  const h=vi.mocked(openBrowserLive).mock.calls[0]![2]
  const reply=vi.fn()
  await act(async()=>{h.receive('Slå op',vi.fn());h.receive('Hvor langt er du?',reply)})
  vi.mocked(api.apiFetch).mockResolvedValueOnce({session_id:'one',run_id:'job',text:'Et øjeblik.'})
  await act(async()=>post.mock.calls[0]![1]('job','one'))
  expect(post).toHaveBeenCalledOnce()
  expect(reply).toHaveBeenCalledWith('Et øjeblik.',false)
  act(()=>result.current.exit())
})

it('offers live WebRTC in WebKit without MediaRecorder and waits for explicit selection',()=>{
  vi.stubGlobal('MediaRecorder',undefined)
  vi.stubGlobal('RTCPeerConnection',class {})
  const {result}=renderHook(()=>useVoiceConversation(config,initial))
  expect(result.current.supported).toBe(true)
  act(()=>result.current.enter())
  expect(result.current.selecting).toBe(true)
  expect(openBrowserLive).not.toHaveBeenCalled()
  expect(openBrowserEleven).not.toHaveBeenCalled()
  act(()=>result.current.exit())
})

it('lets the user type with mic off and keeps the response across a screen change',async()=>{
  const rtc={mute:vi.fn(),stop:vi.fn(),interrupt:vi.fn(),enableAudio:vi.fn(),resume:vi.fn()}
  vi.mocked(openBrowserLive).mockReturnValue(rtc)
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
  act(()=>{result.current.enter();result.current.select();result.current.choose('live')})
  const h=vi.mocked(openBrowserLive).mock.calls[0]![2]
  await act(async()=>{h.state('listening');result.current.toggleMute()})
  await act(async()=>{expect(result.current.write('Slå op')).toBe(true)})
  expect(send).toHaveBeenCalledOnce()
  act(()=>result.current.toggleMute())
  const hidden=vi.spyOn(document,'hidden','get').mockReturnValue(true)
  act(()=>{document.dispatchEvent(new Event('visibilitychange'))})
  expect(result.current.paused).toBe(true)
  expect(rtc.stop).toHaveBeenCalledOnce()
  rerender({...initial,status:'done',runId:'own',blocks:[{type:'text',text:'Fandt den.'}] as never[]})
  hidden.mockRestore()
  expect(rtc.resume).not.toHaveBeenCalled()
  expect(result.current.lines.map(x=>x.text)).toEqual(['Slå op','Fandt den.'])
  act(()=>result.current.pause())
  await act(async()=>vi.mocked(openBrowserLive).mock.calls[1]![2].state('listening'))
  expect(rtc.resume).toHaveBeenCalledWith('Fandt den.',expect.any(AbortSignal))
  await act(async()=>{result.current.repeat()})
  expect(rtc.resume).toHaveBeenCalledTimes(2)
  expect(send).toHaveBeenCalledOnce()
  act(()=>result.current.exit())
  expect(result.current.lines).toEqual([])
})

it('streams complete public sentences only once before a long tool finishes',async()=>{
  const rtc={mute:vi.fn(),stop:vi.fn(),interrupt:vi.fn(),enableAudio:vi.fn(),resume:vi.fn()}
  vi.mocked(openBrowserLive).mockReturnValue(rtc)
  const {result,rerender}=renderHook(o=>useVoiceConversation(config,o),{initialProps:initial})
  act(()=>{result.current.enter();result.current.select();result.current.choose('live')})
  const h=vi.mocked(openBrowserLive).mock.calls[0]![2],reply=vi.fn()
  await act(async()=>{h.state('listening');h.receive('Slå op',reply)})
  const first='Jeg undersøger det i din kalender.'
  const work={...initial,status:'working',runId:'own',blocks:[{type:'text',text:'<think>Hemmelig</think>'+first+' Du har'}] as never[]}
  rerender(work)
  rerender({...work})
  expect(reply.mock.calls).toEqual([[first,false]])
  rerender({...work,status:'done',blocks:[{type:'text',text:first+' Du har fri.'}] as never[]})
  expect(reply.mock.calls).toEqual([[first,false],[' Du har fri.',true]])
  act(()=>result.current.exit())
})
