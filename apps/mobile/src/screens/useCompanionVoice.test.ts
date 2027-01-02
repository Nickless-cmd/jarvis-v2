import { act,renderHook } from '@testing-library/react-native'
import { AppState } from 'react-native'
import { useCompanionVoice } from './useCompanionVoice'
import { STANDARD } from '../lib/chatSettings'
import { audioChoices } from '../lib/voicePreferences'
import { jarvisLive } from '../lib/jarvisLive'
import { speechEngine } from '../lib/speechEngine'
import { hentKodeAdgang } from '../lib/apiClient'
jest.mock('../lib/jarvisLive',()=>({jarvisLive:jest.fn()}))
jest.mock('../lib/microphonePermission',()=>({microphonePermission:async()=>({granted:true})}))
jest.mock('../lib/speechEngine',()=>({speechEngine:jest.fn()}))
jest.mock('../lib/apiClient',()=>({hentKodeAdgang:jest.fn()}))
jest.mock('../lib/voicePreferences',()=>({audioChoices:jest.fn()}))
jest.mock('../lib/readAloud',()=>({stopReading:jest.fn()}))
jest.mock('expo-keep-awake',()=>({activateKeepAwakeAsync:async()=>{},deactivateKeepAwake:async()=>{}}))
jest.mock('./useVoiceTurn',()=>({useVoiceTurn:()=>({exit:jest.fn(),active:false})}))
describe.each(['jesper','jarvis'])('Live med %s',provider=>{
it.each([['code',true],['chat',true],['chat',false]])('bruger aktuel tråd og rettigheder i %s med Desk %s',async (mode,access)=>{
 jest.clearAllMocks()
 ;(audioChoices as jest.Mock).mockResolvedValue({live:true,fullTools:true,liveProvider:provider==='jarvis'?'jarvis':undefined})
 AppState.currentState='active'
 const send=jest.fn()
 const stop=jest.fn()
 const end=jest.fn()
 const interrupt=jest.fn()
 const reply=jest.fn()
 const config={apiBaseUrl:'https://example.test',authToken:'tok'}
 const opts:any={mode,config,settings:{...STANDARD,vaerktoejer:'fuldt',spoergFoerst:true},
   sessions:{activeId:'same',activeSession:{id:'same',kind:mode}},
   stream:{send,stop,hasPendingSend:()=>false,ejerSession:'same',state:{status:'done',activeRunId:'old',blocks:[]}}}
 ;(hentKodeAdgang as jest.Mock).mockResolvedValue({kraevAktivt:true,kodeTilladt:access})
 const selected = (provider==='jarvis'?jarvisLive:speechEngine) as jest.Mock
 ;(selected).mockReturnValue({stop:end,interrupt})
 const hook = await renderHook(useCompanionVoice,{initialProps:opts})
 await act(async()=>{await hook.result.current.enter()})
 expect(hook.result.current.live?.provider).toBe(provider)
 expect(provider==='jarvis'?speechEngine:jarvisLive).not.toHaveBeenCalled()
 expect(selected).toHaveBeenCalledTimes(1)
 if (provider==='jarvis') expect(selected.mock.calls[0][1]).toBe(mode)
 const bridge=selected.mock.calls[0].at(-1)
 await act(async()=>{bridge.state('listening');bridge.receive('Hej',reply)})
 expect(send).toHaveBeenCalledWith(config,'same','Hej',expect.objectContaining({mode:access?'code':'chat',approvalMode:'ask',thinkingMode:'think'}))
 await act(async()=>{send.mock.calls[0][3].onAccepted('new')})
 await hook.rerender({...opts,stream:{...opts.stream,state:{status:'done',activeRunId:'new',blocks:[]},completed:{runId:'new',text:'Hej igen.'}}})
 expect(reply).toHaveBeenCalledWith('Hej igen.',true)
 expect(hook.result.current.live?.lines.map(x=>x.text)).toEqual(['Hej','Hej igen.'])
 await act(async()=>{bridge.state('speaking')})
 await act(async()=>{hook.result.current.interrupt()})
 expect(interrupt).toHaveBeenCalled()
 expect(stop).not.toHaveBeenCalled()
 await act(async()=>{hook.result.current.exit()})
 await act(async()=>{bridge.receive('Lukket',reply)})
 expect(end).toHaveBeenCalled()
 expect(send).toHaveBeenCalledTimes(1)
})
})
