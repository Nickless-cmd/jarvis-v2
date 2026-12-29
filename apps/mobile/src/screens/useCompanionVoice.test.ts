import { act,renderHook } from '@testing-library/react-native'
import { AppState } from 'react-native'
import { useCompanionVoice } from './useCompanionVoice'
import { STANDARD } from '../lib/chatSettings'
import { speechEngine } from '../lib/speechEngine'
import { hentKodeAdgang } from '../lib/apiClient'
jest.mock('../lib/speechEngine',()=>({speechEngine:jest.fn()}))
jest.mock('../lib/apiClient',()=>({hentKodeAdgang:jest.fn()}))
jest.mock('../lib/voicePreferences',()=>({audioChoices:async()=>({live:true,fullTools:true})}))
jest.mock('../lib/readAloud',()=>({stopReading:jest.fn()}))
jest.mock('expo-keep-awake',()=>({activateKeepAwakeAsync:async()=>{},deactivateKeepAwake:async()=>{}}))
jest.mock('./useVoiceTurn',()=>({useVoiceTurn:()=>({exit:jest.fn(),active:false})}))
it.each([['code',true],['chat',true],['chat',false]])('bruger aktuel tråd og rettigheder i %s med Desk %s',async (mode,access)=>{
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
 ;(speechEngine as jest.Mock).mockReturnValue({stop:end,interrupt})
 const hook = await renderHook(useCompanionVoice,{initialProps:opts})
 await act(async()=>{await hook.result.current.enter()})
 const bridge=(speechEngine as jest.Mock).mock.calls.at(-1)[1]
 await act(async()=>{bridge.state('listening');bridge.receive('Hej',reply)})
 expect(send).toHaveBeenCalledWith(config,'same','Hej',expect.objectContaining({mode:access?'code':'chat',approvalMode:'ask'}))
 await act(async()=>{send.mock.calls[0][3].onAccepted('new')})
 await hook.rerender({...opts,stream:{...opts.stream,state:{status:'done',activeRunId:'new',blocks:[]},completed:{runId:'new',text:'Hej igen.'}}})
 expect(reply).toHaveBeenCalledWith('Hej igen.',true)
 await act(async()=>{bridge.state('speaking')})
 await act(async()=>{hook.result.current.interrupt()})
 expect(interrupt).toHaveBeenCalled()
 expect(stop).not.toHaveBeenCalled()
 await act(async()=>{hook.result.current.exit()})
 await act(async()=>{bridge.receive('Lukket',reply)})
 expect(end).toHaveBeenCalled()
 expect(send).toHaveBeenCalledTimes(1)
})
