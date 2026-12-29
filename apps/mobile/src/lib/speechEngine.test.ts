import { speechEngine } from './speechEngine'
import { openJesperRTC, type JesperCallbacks } from './jesperRTC'
import { liveCheck } from './liveCheck'
import { microphonePermission } from './microphonePermission'
import { apiFetch } from './apiClient'

jest.mock('./apiClient', () => ({apiFetch:jest.fn()}))
jest.mock('./jesperRTC', () => ({openJesperRTC:jest.fn()}))
jest.mock('./microphonePermission', () => ({microphonePermission:jest.fn()}))
const config = {apiBaseUrl:'https://example.test/',authToken:'tok',localUserId:'first'}
const original = global.WebSocket
const send = jest.fn()
const close = jest.fn()
const device = {conversationId:'conv', mute:jest.fn(), interrupt:jest.fn(), end:jest.fn(async()=>{})}
const handlers = {receive:jest.fn(),state:jest.fn(),closed:jest.fn()}
let ws: WebSocket
let callbacks: JesperCallbacks
const message = (data:unknown) => ws.onmessage!({data:JSON.stringify(data)} as MessageEvent)
async function ready() {
  await jest.advanceTimersByTimeAsync(1)
  ws.onopen!({} as Event)
  message({type:'bound'})
  message({type:'ready'})
  await jest.advanceTimersByTimeAsync(1)
}
beforeEach(() => {
  jest.useFakeTimers()
  jest.clearAllMocks()
  global.WebSocket = jest.fn().mockImplementation(url=> ws={url,send,close} as unknown as WebSocket) as any
  ;(microphonePermission as jest.Mock).mockResolvedValue({granted:true})
  ;(apiFetch as jest.Mock).mockResolvedValue({conversation_id:'conv',ticket:'bind',token:'rtc'})
  ;(openJesperRTC as jest.Mock).mockImplementation(async (_,options)=>{callbacks=options;return device})
})
afterEach(()=>{ global.WebSocket=original; jest.useRealTimers() })

it('afventer godkendt bro, dropper forældede svar og lukker begge veje',async()=>{
  const call=speechEngine(config,handlers)
  await ready()
  expect(ws.url).toBe('wss://example.test/voice/engine/mobile')
  expect(send).toHaveBeenCalledWith(JSON.stringify({type:'bind',ticket:'bind'}))
  expect(handlers.state).toHaveBeenLastCalledWith('listening')
  message({type:'turn',id:'1',text:'hej'})
  message({type:'turn',id:'2',text:'vent'})
  handlers.receive.mock.calls[0][1]('gammelt',true)
  expect(send).toHaveBeenCalledTimes(1)
  handlers.receive.mock.calls[1][1]('ja',false)
  callbacks.mode(true)
  call.interrupt()
  expect(send).toHaveBeenLastCalledWith(JSON.stringify({type:'answer',id:'2',text:'',final:true}))
  expect(device.interrupt).toHaveBeenCalled()
  call.stop()
  message({type:'turn',id:'3',text:'sen'})
  expect(handlers.receive).toHaveBeenCalledTimes(2)
  expect(device.end).toHaveBeenCalledTimes(1)
  expect(close).toHaveBeenCalledTimes(1)
})
it('lukker før netværk ved manglende samtykke',async()=>{
  ;(microphonePermission as jest.Mock).mockResolvedValueOnce({granted:false})
  speechEngine(config,handlers)
  await jest.advanceTimersByTimeAsync(1)
  expect(apiFetch).not.toHaveBeenCalled()
  expect(handlers.closed).toHaveBeenCalledWith(expect.stringContaining('mikrofonen'))
})
it.each([true,false])('liveprøven kræver afbrydelsessignal for at bekræfte afbrydelse (%s)',async flag=>{
  const result=liveCheck(config,true,new AbortController(),jest.fn())
  await ready()
  message({type:'turn',id:'1',text:'hej'})
  callbacks.mode(true)
  if(flag) callbacks.interrupted!()
  callbacks.mode(false)
  message({type:'turn',id:'2',text:'stop'})
  callbacks.mode(true)
  callbacks.mode(false)
  await jest.advanceTimersByTimeAsync(2500)
  expect((await result).includes('Afbrydelse')).toBe(flag)
  expect(device.end).toHaveBeenCalled()
})
