import {resumeSpeech} from './resumeSpeech'
import {synthesizeTtsToFile} from './voiceApi'
import {playSpeech,forgetSpeech} from './speechPlayback'

jest.mock('./speechPlayback',()=>({playSpeech:jest.fn(),forgetSpeech:jest.fn()}))
jest.mock('./voiceApi',()=>({synthesizeTtsToFile:jest.fn()}))
const config={} as Parameters<typeof resumeSpeech>[0]
beforeEach(()=>{jest.resetAllMocks()})

it.each(['openai','elevenlabs'] as const)('holder sig til %s efter et netudfald',async provider=>{
  const controller=new AbortController()
  const cancel=jest.fn()
  ;(synthesizeTtsToFile as jest.Mock).mockResolvedValue({uri:'file:///pending.mp3',provider})
  ;(playSpeech as jest.Mock).mockReturnValue({cancel,done:Promise.resolve(true)})
  await resumeSpeech(config,provider,'Svaret',controller.signal)
  expect(synthesizeTtsToFile).toHaveBeenCalledWith(config,'Svaret',controller.signal,provider)
  expect(playSpeech).toHaveBeenCalledWith('file:///pending.mp3')
  controller.abort()
  expect(cancel).not.toHaveBeenCalled()
})

it('sletter filen og forbliver tavs ved pause under syntesen',async()=>{
  const controller=new AbortController()
  ;(synthesizeTtsToFile as jest.Mock).mockResolvedValue({uri:'file:///sent.mp3',provider:'openai'})
  const result=resumeSpeech(config,'openai','Hej',controller.signal)
  controller.abort()
  await result
  expect(forgetSpeech).toHaveBeenCalledWith('file:///sent.mp3')
  expect(playSpeech).not.toHaveBeenCalled()
})
