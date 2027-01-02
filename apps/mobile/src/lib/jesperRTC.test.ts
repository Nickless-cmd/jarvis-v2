import { AppState } from 'react-native'
import { openJesperRTC } from './jesperRTC'
import { microphonePermission } from './microphonePermission'

jest.mock('./microphonePermission', () => ({ microphonePermission: jest.fn() }))
jest.mock('@elevenlabs/client', () => ({ WebRTCConnection: { create: jest.fn() } }))
jest.mock('@livekit/react-native', () => ({
  AndroidAudioTypePresets: { communication: { audioMode: 'inCommunication' } },
  AudioSession: {
    configureAudio: jest.fn(async () => {}),
    startAudioSession: jest.fn(async () => {}),
    stopAudioSession: jest.fn(async () => {}),
  },
}))

const { WebRTCConnection: sdk } = jest.requireMock('@elevenlabs/client')
const { AudioSession: audio } = jest.requireMock('@livekit/react-native')
const permission = microphonePermission as jest.Mock
const callbacks = { connected: jest.fn(), mode: jest.fn(), message: jest.fn(), closed: jest.fn() }
const track = { mute: jest.fn(), unmute: jest.fn(), stop: jest.fn() }
const remote = { getVolume: () => 0.7, setVolume: jest.fn() }
const mic = jest.fn()
const room = { localParticipant: { setMicrophoneEnabled: mic }, remoteParticipants: new Map([['agent',remote]]) }
const connection = {
  conversationId: 'conv_123',
  getRoom: () => room,
  close: jest.fn(),
  sendMessage: jest.fn(),
  onOutgoingMessage: jest.fn(),
  onModeChange: jest.fn(),
  onMessage: jest.fn(),
  onDisconnect: jest.fn(),
}
const initial = AppState.currentState
let change: (state: string) => void
const remove = jest.fn()

beforeEach(() => {
  jest.clearAllMocks()
  AppState.currentState = 'active'
  jest.spyOn(AppState, 'addEventListener').mockImplementation((_, listener) => {
    change = listener as (state: string) => void
    return { remove }
  })
  permission.mockResolvedValue({granted: true})
  sdk.create.mockResolvedValue(connection)
  mic.mockResolvedValue({ track })
})
afterEach(() => {
  jest.restoreAllMocks()
  jest.useRealTimers()
  AppState.currentState = initial
})

it('åbner ikke lyd uden aktiv app, gyldig opstart og tilladelse', async () => {
  const controller = new AbortController()
  controller.abort()
  await expect(openJesperRTC('token', { ...callbacks, signal: controller.signal })).rejects.toThrow()
  await expect(openJesperRTC(' ', callbacks)).rejects.toThrow()
  AppState.currentState = 'background'
  await expect(openJesperRTC('token', callbacks)).rejects.toThrow()
  expect(permission).not.toHaveBeenCalled()
  AppState.currentState = 'active'
  permission.mockResolvedValueOnce({granted:false})
  await expect(openJesperRTC('token', callbacks)).rejects.toThrow(/mikrofonen/)
  expect(audio.startAudioSession).not.toHaveBeenCalled()
  expect(sdk.create).not.toHaveBeenCalled()
})

it('afviser en forkert samtale uden at publicere mikrofonen', async () => {
  await expect(openJesperRTC('token', { ...callbacks, expectedConversationId: 'conv_456' })).rejects.toThrow()
  expect(mic).not.toHaveBeenCalled()
  expect(connection.close).toHaveBeenCalledTimes(1)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
})

it('binder WebRTC, publicerer én mikrofon, følger flere taleture og lukker én gang', async () => {
  const session = await openJesperRTC('token', { ...callbacks, expectedConversationId: 'conv_123' })
  await expect(openJesperRTC('token2', callbacks)).rejects.toThrow(/allerede/)
  expect(sdk.create).toHaveBeenCalledWith(expect.objectContaining({
    conversationToken:'token', connectionType:'webrtc', textOnly:true,
  }))
  expect(mic).toHaveBeenCalledWith(true,{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1})
  expect(mic).toHaveBeenCalledTimes(1)
  expect(session.conversationId).toBe('conv_123')
  expect(callbacks.connected).toHaveBeenCalledWith('conv_123')
  const mode = connection.onModeChange.mock.calls[0]![0]
  const message = connection.onMessage.mock.calls[0]![0]
  const disconnect = connection.onDisconnect.mock.calls[0]![0]
  message({type:'ping', ping_event:{event_id:14}})
  expect(connection.sendMessage).toHaveBeenCalledWith({type:'pong',event_id:14})
  message({type:'user_transcript',user_transcription_event:{user_transcript:'Hej'}})
  message({type:'agent_response',agent_response_event:{agent_response:'Hej med dig!'}})
  expect(callbacks.message.mock.calls).toEqual([['user','Hej'],['agent','Hej med dig!']])
  mode('speaking')
  session.interrupt()
  expect(connection.sendMessage).toHaveBeenCalledWith({type:'user_activity'})
  expect(remote.setVolume).toHaveBeenLastCalledWith(0)
  expect(callbacks.mode).toHaveBeenLastCalledWith(false)
  message({type:'interruption'})
  expect(remote.setVolume).toHaveBeenLastCalledWith(0.7)
  mode('speaking')
  expect(callbacks.mode).toHaveBeenLastCalledWith(true)
  mode('listening')
  await session.mute(true)
  await session.mute(false)
  expect(track.mute).toHaveBeenCalledTimes(1)
  expect(track.unmute).toHaveBeenCalledTimes(1)
  change('background')
  disconnect({reason:'error'})
  await session.end()
  mode('speaking')
  expect(callbacks.mode).toHaveBeenLastCalledWith(false)
  expect(callbacks.closed).toHaveBeenCalledTimes(1)
  expect(callbacks.closed).toHaveBeenCalledWith(undefined)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
  expect(connection.close).toHaveBeenCalledTimes(1)
  expect(remove).toHaveBeenCalledTimes(1)
})

it('lukker en forsinket forbindelse uden mikrofon, også mens en ny samtale kører', async () => {
  const controller = new AbortController()
  let resolve!: (value: typeof connection) => void
  const late = new Promise<typeof connection>(done => { resolve = done })
  const created = new Promise<void>(done => {
    sdk.create.mockImplementationOnce(() => { done(); return late })
  })
  const opening = openJesperRTC('token', {...callbacks,signal:controller.signal})
  await created
  controller.abort()
  await expect(opening).rejects.toThrow(/lukket/)
  const session = await openJesperRTC('new', callbacks)
  const stale = { ...connection, close: jest.fn() }
  resolve(stale)
  await late
  expect(stale.close).toHaveBeenCalledTimes(1)
  expect(mic).toHaveBeenCalledTimes(1)
  expect(callbacks.connected).toHaveBeenCalledTimes(1)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
  await session.end()
})

it('stopper et mikrofonspor publiceret efter appen er gået i baggrunden', async () => {
  let resolve!: (value: {track: typeof track}) => void
  const late = new Promise(done => { resolve = done })
  const publishing = new Promise<void>(done => {
    mic.mockImplementationOnce(() => { done(); return late })
  })
  const opening = openJesperRTC('token', callbacks)
  await publishing
  change('background')
  await expect(opening).rejects.toThrow(/lukket/)
  resolve({track})
  await late
  expect(track.stop).toHaveBeenCalledTimes(1)
  expect(callbacks.connected).not.toHaveBeenCalled()
})

it('frigiver lydsessionen ved timeout og ved fejl uden at vise token', async () => {
  jest.useFakeTimers()
  sdk.create.mockImplementationOnce(() => new Promise(() => {}))
  const opening = expect(openJesperRTC('private', callbacks)).rejects.toThrow(/forbinde/)
  await jest.advanceTimersByTimeAsync(36000)
  await opening
  sdk.create.mockRejectedValueOnce(new Error('wss://server?token=private'))
  await expect(openJesperRTC('private', callbacks)).rejects.not.toThrow('private')
  expect(JSON.stringify(callbacks.closed.mock.calls)).not.toContain('private')
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(2)
})

it('lukker straks ved mikrofonfejl fremfor at vise en falsk mute-tilstand', async () => {
  const session = await openJesperRTC('token', callbacks)
  track.mute.mockRejectedValueOnce(new Error('device'))
  await expect(session.mute(true)).rejects.toThrow(/afbrudt/)
  expect(connection.close).toHaveBeenCalledTimes(1)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
})
