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
