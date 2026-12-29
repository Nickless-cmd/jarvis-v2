import { jarvisLive } from './jarvisLive'
import { openJarvisRTC, type JarvisRTCOptions } from './jarvisRTC'
import { liveCheck } from './liveCheck'

jest.mock('./jarvisRTC',()=>({openJarvisRTC:jest.fn()}))
jest.mock('./speechEngine',()=>({speechEngine:jest.fn()}))
const config = {apiBaseUrl:'https://example.test/',authToken:'tok',localUserId:'first'}
const handlers = {receive:jest.fn(),state:jest.fn(),caption:jest.fn(),closed:jest.fn()}
const rtc = {mute:jest.fn(),interrupt:jest.fn(),end:jest.fn(async()=>{}),send:jest.fn()}
let opts:JarvisRTCOptions
const input = {type:'session.input_transcript.delta',event_id:'1',start_ms:200,end_ms:400,delta:'Hej'}
const request = {type:'session.delegation.created',event_id:'2',offset_ms:400,delegation:{id:'req',target:'client'}}
const response = {type:'session.output_transcript.delta',event_id:'3',start_ms:480,end_ms:680,delta:'Velkommen'}
beforeEach(()=>{
  jest.useFakeTimers()
  jest.clearAllMocks()
  ;(openJarvisRTC as jest.Mock).mockImplementation(async (_,options) => {
    opts=options
    opts.event({type:'session.started'})
    opts.event(input)
    opts.event(request)
    return rtc
  })
})
afterEach(()=>jest.useRealTimers())
it('venter på samme Jarvis-tur efter en lang pause og lukker for sene hændelser',async()=>{
  const call=jarvisLive(config,'code',handlers)
  await jest.advanceTimersByTimeAsync(93000)
  expect(handlers.receive).toHaveBeenCalledWith('Hej',expect.any(Function))
  expect(opts.mode).toBe('code')
  expect(opts.probe).toBe(false)
  expect(await call.toggleMute()).toBe(true)
  expect(rtc.mute).toHaveBeenCalledWith(true)
  handlers.receive.mock.calls[0][1]('Velkommen',true)
  expect(rtc.send).toHaveBeenCalledWith(expect.objectContaining({delegation_id:'req',content:'Velkommen'}))
  opts.event(response)
  expect(handlers.caption).toHaveBeenLastCalledWith('agent','Velkommen')
  call.interrupt()
  expect(rtc.interrupt).toHaveBeenCalledTimes(1)
  call.stop()
  expect(opts.signal.aborted).toBe(true)
  opts.closed('fejl')
  expect(handlers.closed).not.toHaveBeenCalled()
})
it('holder prøver ude af både samtalen og værktøjerne ved uventet delegering',async()=>{
  const call=jarvisLive(config,'chat',handlers,true)
  await jest.advanceTimersByTimeAsync(2000)
  expect(handlers.receive).not.toHaveBeenCalled()
  expect(rtc.send).not.toHaveBeenCalled()
  call.stop()
})
it('prøver den valgte stemme og afslutter efter oplæsningen',async()=>{
  const status=jest.fn()
  const result=liveCheck(config,true,new AbortController(),status,'jarvis')
  await jest.advanceTimersByTimeAsync(500)
  expect(opts.probe).toBe(true)
  expect(opts.mode).toBe('code')
  opts.event(response)
  await jest.advanceTimersByTimeAsync(4000)
  expect(await result).toContain('Jarvis Live')
  expect(opts.signal.aborted).toBe(true)
})
