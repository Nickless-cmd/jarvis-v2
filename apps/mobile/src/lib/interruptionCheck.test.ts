import { NativeModules } from 'react-native'
import { createAudioPlayer } from 'expo-audio'
import { deleteAsync } from 'expo-file-system/legacy'
import { checkInterruption } from './interruptionCheck'
import { synthesizeTtsToFile, transcribeAudio } from './voiceApi'
import { BARGE_POLL_MS } from './voiceActivity'

jest.mock('./voiceApi', () => ({
  synthesizeTtsToFile: jest.fn(async () => ({uri:'file:///test.mp3',provider:'elevenlabs'})),
  transcribeAudio: jest.fn(),
}))

const config = {apiBaseUrl:'https://test.invalid/',authToken:'tok'}
const original = NativeModules.VoiceClip
beforeEach(() => {
  jest.useFakeTimers()
  jest.clearAllMocks()
  NativeModules.VoiceClip = {trim:jest.fn(async () => 'file:///new.m4a')}
})
afterEach(() => {
  NativeModules.VoiceClip = original
  jest.useRealTimers()
})

async function run() {
  let db = -65
  let update!: (s:{didJustFinish:boolean})=>void
  const player = {addListener:jest.fn((_event, fn) => {update = fn}), play:jest.fn(),
    release:jest.fn(), pause:jest.fn(), remove:jest.fn(),volume:1}
  ;(createAudioPlayer as jest.Mock).mockReturnValueOnce(player)
  const recorder = {
    getStatus: () => ({isRecording:true,metering:db}),
    prepareToRecordAsync:jest.fn(async () => {}), record:jest.fn(),
    stop:jest.fn(async () => ({url:'file:///old.m4a'})),uri:'file:///old.m4a',
  }
  const controller = new AbortController()
  const done = checkInterruption(config,'elevenlabs',recorder as never,controller,jest.fn())
  await jest.advanceTimersByTimeAsync(600)
  expect(synthesizeTtsToFile).toHaveBeenCalledTimes(1)
  expect(player.play).toHaveBeenCalledTimes(1)
  return {player,recorder,controller,done,finish:()=>update({didJustFinish:true}),level:(n:number)=>{db=n}}
}

it('afslutter efter vedvarende tale og klipper udelukkende på telefonen',async () => {
  const {player,recorder,level,done} = await run()
  level(-18)
  await jest.advanceTimersByTimeAsync(BARGE_POLL_MS*2)
  expect(player.volume).toBeCloseTo(.1)
  await jest.advanceTimersByTimeAsync(BARGE_POLL_MS*4)
  expect(await done).toContain('Afbrydelse registreret')
  expect(player.release).toHaveBeenCalledTimes(1)
  expect(recorder.stop).toHaveBeenCalledTimes(1)
  expect(NativeModules.VoiceClip.trim.mock.calls[0][1]).toBeGreaterThan(0)
  for(const key of ['old','new']) expect(deleteAsync).toHaveBeenCalledWith('file:///'+key+'.m4a',{idempotent:true})
  expect(transcribeAudio).not.toHaveBeenCalled()
})

it('afspiller færdig ved ekko og sletter optagelsen',async () => {
  const {player,level,finish,done} = await run()
  level(-20)
  await jest.advanceTimersByTimeAsync(BARGE_POLL_MS*2)
  level(-60)
  await jest.advanceTimersByTimeAsync(BARGE_POLL_MS*5)
  expect(player.volume).toBe(1)
  finish()
  expect(await done).toContain('Ingen afbrydelse')
  expect(deleteAsync).toHaveBeenCalledWith('file:///old.m4a',{idempotent:true})
  expect(NativeModules.VoiceClip.trim).not.toHaveBeenCalled()
  expect(transcribeAudio).not.toHaveBeenCalled()
})

it('forlader prøven med optageren slukket',async () => {
  const {controller,recorder,done,player} = await run()
  controller.abort()
  expect(await done).toBe('')
  expect(recorder.stop).toHaveBeenCalledTimes(1)
  expect(player.release).toHaveBeenCalledTimes(1)
  expect(transcribeAudio).not.toHaveBeenCalled()
})
