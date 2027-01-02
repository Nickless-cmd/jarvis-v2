import { AppState } from 'react-native'
import { apiFetch } from './apiClient'
import { microphonePermission } from './microphonePermission'
import { openJarvisRTC, type JarvisRTCOptions } from './jarvisRTC'
import { openJesperRTC } from './jesperRTC'

jest.mock('./apiClient', () => ({ apiFetch: jest.fn() }))
jest.mock('./microphonePermission', () => ({ microphonePermission: jest.fn() }))
jest.mock('@livekit/react-native', () => ({
  AndroidAudioTypePresets: { communication: { manageAudioFocus: true } },
  AudioSession: {
    configureAudio: jest.fn(async () => {}),
    startAudioSession: jest.fn(async () => {}),
    stopAudioSession: jest.fn(async () => {}),
  },
}))
jest.mock('@livekit/react-native-webrtc', () => ({
  mediaDevices: { getUserMedia: jest.fn() }, RTCPeerConnection: jest.fn(),
}))

const { AudioSession: audio } = jest.requireMock('@livekit/react-native')
const { mediaDevices, RTCPeerConnection } = jest.requireMock('@livekit/react-native-webrtc')
const config = { apiBaseUrl: 'https://server.example.test', authToken: 'test' }
const initial = AppState.currentState
const started = { type: 'session.started', session: { id: 'live_123' } }
let controller: AbortController
let options: JarvisRTCOptions
let change: (state: string) => void
const remove = jest.fn()
const event = jest.fn()
const closed = jest.fn()
function emitter() {
  const handlers = new Map<string, (payload: any) => void>()
  return {
    addEventListener: (key:string, fn:(payload:any)=>void) => handlers.set(key,fn),
    removeEventListener: (key:string) => handlers.delete(key),
    emit: (key:string, payload: any = {}) => handlers.get(key)?.(payload),
  }
}
function devices() {
  const track = { ...emitter(), kind: 'audio', enabled: true, readyState: 'live', stop: jest.fn() }
  const remote = { ...emitter(), kind: 'audio', enabled: true }
  const stream = { getTracks: () => [track], getAudioTracks: () => [track], release: jest.fn() }
  const channel = { ...emitter(), send: jest.fn(), close: jest.fn(), readyState: 'open' }
  const peer = {
    ...emitter(), addTrack: jest.fn(() => 'sender'), removeTrack: jest.fn(), close: jest.fn(),
    createDataChannel: jest.fn(() => channel), connectionState: 'connected', iceGatheringState: 'complete',
    createOffer: jest.fn(async () => ({ type:'offer', sdp:'early' })),
    localDescription: { type:'offer', sdp:'complete' },
    setLocalDescription: jest.fn(async () => {}),
    setRemoteDescription: jest.fn(async () => {}),
  }
  return { track, remote, stream, channel, peer }
}
let d: ReturnType<typeof devices>
const message = (packet: object) => d.channel.emit('message', { data: JSON.stringify(packet) })
const tick = () => jest.advanceTimersByTimeAsync(0)
async function start() {
  const pending = openJarvisRTC(config,options)
  await tick()
  d.peer.emit('track', {track:d.remote})
  message(started)
  return pending
}
beforeEach(() => {
  jest.useFakeTimers()
  jest.clearAllMocks()
  controller = new AbortController()
  options = { mode: 'chat', probe: false, signal: controller.signal, event, closed }
  AppState.currentState = 'active'
  jest.spyOn(AppState, 'addEventListener').mockImplementation((_, listener) => {
    change = listener as (state:string)=>void
    return {remove}
  })
  d = devices()
  ;(microphonePermission as jest.Mock).mockResolvedValue({granted: true})
  ;(apiFetch as jest.Mock).mockResolvedValue({sdp:'answer'})
  mediaDevices.getUserMedia.mockResolvedValue(d.stream)
  RTCPeerConnection.mockImplementation(() => d.peer)
})
afterEach(() => {
  jest.restoreAllMocks()
  jest.useRealTimers()
  AppState.currentState = initial
})

it('venter på ICE og session.started, sender kun færdig SDP og videresender kontrolpakker', async () => {
  d.peer.iceGatheringState = 'gathering'
  const opened = jest.fn()
  const pending = openJarvisRTC(config,{...options,mode:'code',probe:true}).then(rtc => { opened(); return rtc })
  await tick()
  expect(d.peer.createDataChannel).toHaveBeenCalledWith('oai-events')
  expect(mediaDevices.getUserMedia).toHaveBeenCalledWith({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1},video:false})
  expect(d.track.enabled).toBe(false)
  expect(apiFetch).not.toHaveBeenCalled()
  d.peer.iceGatheringState = 'complete'
  d.peer.emit('icegatheringstatechange')
  d.peer.emit('icegatheringstatechange')
  await tick()
  expect(apiFetch).toHaveBeenCalledTimes(1)
  expect(apiFetch).toHaveBeenCalledWith(config,'/voice/jarvis-live/call',{
    method:'POST',body:{sdp:'complete',mode:'code',probe:true}, signal: expect.anything(),
  })
  expect(d.peer.setRemoteDescription).toHaveBeenCalledWith({type:'answer',sdp:'answer'})
  expect(opened).not.toHaveBeenCalled()
  expect(d.channel.send).not.toHaveBeenCalled()
  message(started)
  const rtc = await pending
  expect(d.track.enabled).toBe(true)
  const packet = {type:'session.delegation.created', delegation:{id:'delegate'}}
  message(packet)
  expect(event.mock.calls).toEqual([[started],[packet]])
  const reply = {type:'session.commentary.append',content:'Ja',delegation_id:'delegate'}
  rtc.send(reply)
  expect(d.channel.send).toHaveBeenCalledWith(JSON.stringify(reply))
  await rtc.end()
  expect(d.stream.release).toHaveBeenCalledTimes(1)
  expect(d.peer.removeTrack).toHaveBeenCalledWith('sender')
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
  expect(d.channel.send).toHaveBeenLastCalledWith(JSON.stringify({type:'session.close'}))
  expect(d.peer.close).not.toHaveBeenCalled()
  message({type:'session.closed'})
  expect(d.peer.close).toHaveBeenCalledTimes(1)
  expect(closed).not.toHaveBeenCalled()
})

it('adskiller mikrofonmute fra afbrydelse og genoptager lyd ved ny tale eller timeout', async () => {
  const rtc = await start()
  await rtc.mute(true)
  expect(d.track.enabled).toBe(false)
  await rtc.mute(false)
  expect(d.track.enabled).toBe(true)
  rtc.interrupt()
  rtc.interrupt()
  expect(d.remote.enabled).toBe(false)
  expect(d.track.enabled).toBe(true)
  expect(d.channel.send).toHaveBeenCalledTimes(1)
  expect(JSON.parse(d.channel.send.mock.calls[0]![0])).toMatchObject({
    type:'session.instructions.append', delegation_id:null,
  })
  message({type:'session.instructions.appended'})
  expect(d.remote.enabled).toBe(false)
  message({type:'session.input_transcript.delta',delta:'vent'})
  expect(d.remote.enabled).toBe(true)
  rtc.interrupt()
  await jest.advanceTimersByTimeAsync(5000)
  expect(d.remote.enabled).toBe(true)
  controller.abort()
  await rtc.end()
  expect(d.peer.close).toHaveBeenCalledTimes(1)
})

it('stopper straks ved baggrund og ignorerer sene pakker, mute og gentagne stop', async () => {
  const rtc = await start()
  await expect(openJarvisRTC(config,options)).rejects.toThrow(/allerede/)
  change('background')
  expect(d.track.stop).toHaveBeenCalledTimes(1)
  expect(d.remote.enabled).toBe(false)
  expect(d.peer.close).toHaveBeenCalledTimes(1)
  message({type:'session.delegation.created'})
  await rtc.end()
  expect(event).toHaveBeenCalledTimes(1)
  expect(remove).toHaveBeenCalledTimes(1)
  expect(d.stream.release).toHaveBeenCalledTimes(1)
  expect(closed).toHaveBeenCalledTimes(1)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
})

it('åbner ingen mikrofon efter afbrudt start, ved HTTP eller afvist tilladelse', async () => {
  await expect(openJarvisRTC({...config,apiBaseUrl:'http://server.test'},options)).rejects.toThrow(/HTTPS/)
  ;(microphonePermission as jest.Mock).mockResolvedValueOnce({granted:false})
  await expect(openJarvisRTC(config,options)).rejects.toThrow(/mikrofonen/)
  controller.abort()
  await expect(openJarvisRTC(config,options)).rejects.toThrow()
  expect(mediaDevices.getUserMedia).not.toHaveBeenCalled()
  expect(apiFetch).not.toHaveBeenCalled()
})

it('frigiver en forsinket mikrofon efter afbrudt opstart', async () => {
  let complete!: (value:unknown)=>void
  mediaDevices.getUserMedia.mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))
  const opening = openJarvisRTC(config,options)
  await tick()
  controller.abort()
  await expect(opening).rejects.toThrow()
  complete(d.stream)
  await tick()
  expect(d.track.stop).toHaveBeenCalledTimes(1)
  expect(d.stream.release).toHaveBeenCalledTimes(1)
  expect(apiFetch).not.toHaveBeenCalled()
})

it('overskrider ikke startfristen og anvender ikke et sent SDP-svar', async () => {
  let complete!: (value:unknown)=>void
  ;(apiFetch as jest.Mock).mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))
  const result = expect(openJarvisRTC(config,options)).rejects.toThrow(/oprette/)
  await jest.advanceTimersByTimeAsync(31000)
  await result
  expect((apiFetch as jest.Mock).mock.calls[0]![2].signal.aborted).toBe(true)
  complete({sdp:'late'})
  await tick()
  expect(d.peer.setRemoteDescription).not.toHaveBeenCalled()
  expect(d.stream.release).toHaveBeenCalled()
  expect(d.peer.close).toHaveBeenCalled()
})

it('viser ingen rå netværksfejl', async () => {
  ;(apiFetch as jest.Mock).mockRejectedValueOnce(new Error('private SDP'))
  await expect(openJarvisRTC(config,options)).rejects.not.toThrow(/private/)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
  expect(d.peer.close).toHaveBeenCalledTimes(1)
})

it('overlever et kort netværksskift, lukker ved varigt tab', async () => {
  await start()
  d.peer.connectionState = 'disconnected'
  d.peer.emit('connectionstatechange')
  await jest.advanceTimersByTimeAsync(3000)
  d.peer.connectionState = 'connected'
  d.peer.emit('connectionstatechange')
  await jest.advanceTimersByTimeAsync(4000)
  expect(closed).not.toHaveBeenCalled()
  d.peer.connectionState = 'failed'
  d.peer.emit('connectionstatechange')
  await tick()
  expect(closed).toHaveBeenCalledTimes(1)
  expect(audio.stopAudioSession).toHaveBeenCalledTimes(1)
})

it('afbryder den igangværende SDP-anmodning helt ud til fetch', async () => {
  const request = jest.spyOn(global, 'fetch').mockImplementation((_, init) => new Promise((_, reject) => {
    init?.signal?.addEventListener('abort', () => reject(new Error('Aborted')))
  }))
  ;(apiFetch as jest.Mock).mockImplementationOnce(jest.requireActual('./apiClient').apiFetch)
  const opening = openJarvisRTC(config,options)
  await tick()
  const signal = request.mock.calls[0]![1]?.signal
  expect(signal?.aborted).toBe(false)
  controller.abort()
  await expect(opening).rejects.toThrow()
  expect(signal?.aborted).toBe(true)
  expect(d.stream.release).toHaveBeenCalledTimes(1)
  expect(d.peer.setRemoteDescription).not.toHaveBeenCalled()
})

it('holder Jesper ude indtil native lydfokus er frigivet og frigiver også låsen ved fejl', async () => {
  const rtc = await start()
  let release!: () => void
  audio.stopAudioSession.mockImplementationOnce(() => new Promise<void>(resolve => { release = resolve }))
  const stopping = rtc.end()
  await tick()
  const jesper = () => openJesperRTC('token',{ mode:jest.fn(),connected:jest.fn(),closed:jest.fn() })
  await expect(jesper()).rejects.toThrow(/allerede/)
  release()
  await stopping
  change('background')
  expect(d.peer.close).toHaveBeenCalledTimes(1)
  ;(microphonePermission as jest.Mock).mockResolvedValueOnce({granted:false})
  await expect(jesper()).rejects.toThrow(/mikrofonen/)
  await start()
  controller.abort()
  await tick()
})
