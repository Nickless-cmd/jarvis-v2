import { createAudioPlayer } from 'expo-audio'
import { deleteAsync } from 'expo-file-system/legacy'
import { playSpeech } from './speechPlayback'

it('frigiver fil og kø når Android ikke kan afkode svaret', async () => {
  const remove = jest.fn()
  ;(createAudioPlayer as jest.Mock).mockReturnValueOnce({
    addListener: jest.fn((_event, handler) => { handler({error:'decoder'}) }),
    play: jest.fn(), remove,
  })
  const clip = playSpeech('file:///cache/a.mp3')
  expect(await clip.done).toBe(false)
  clip.cancel()
  expect(remove).toHaveBeenCalledTimes(1)
  expect(deleteAsync).toHaveBeenCalledWith('file:///cache/a.mp3', {idempotent: true})
})

it('afbryd lukker også en afspiller, som ikke udsender status', async () => {
  const remove = jest.fn()
  ;(createAudioPlayer as jest.Mock).mockReturnValueOnce({
    addListener: jest.fn(), play: jest.fn(), remove,
  })
  const clip = playSpeech('file:///cache/b.mp3')
  clip.cancel()
  expect(await clip.done).toBe(false)
  expect(remove).toHaveBeenCalledTimes(1)
})

it('afslutter en fastlåst afspiller trods fortsat playing-status', async () => {
  jest.useFakeTimers()
  try {
    let update!: (s: { playing: boolean; currentTime: number }) => void
    const remove = jest.fn()
    ;(createAudioPlayer as jest.Mock).mockReturnValueOnce({
      addListener: jest.fn((_event, handler) => { update = handler }), play: jest.fn(), remove,
    })
    const clip = playSpeech('file:///cache/c.mp3')
    for (let i = 0; i < 13; i++) {
      update({ playing: true, currentTime: 0 })
      jest.advanceTimersByTime(1000)
    }
    expect(remove).toHaveBeenCalledTimes(1)
    expect(await clip.done).toBe(false)
  } finally { jest.useRealTimers() }
})

it('frigiver hver Android-session, også efter mange korte replikker, afbrydelser og fejl', async () => {
  for (let i = 0; i < 96; i++) {
    let update!: (s: { didJustFinish?:boolean; error?:string }) => void
    const release = jest.fn()
    const remove = jest.fn(() => { if (i % 5 === 0) throw new Error('fjernet') })
    ;(createAudioPlayer as jest.Mock).mockReturnValueOnce({
      addListener: jest.fn((_event, handler) => { update = handler }), play: jest.fn(),
      pause:jest.fn(), release, remove,
    })
    const clip = playSpeech('file:///cache/svar-' + i + '.mp3')
    if (i % 3 === 0) update({ didJustFinish: true })
    else if (i % 3 === 1) update({error:'decoder'})
    else clip.cancel()
    expect(await clip.done).toBe(i % 3 === 0)
    clip.cancel()
    update({ didJustFinish: true })
    expect(remove).toHaveBeenCalledTimes(1)
    expect(release).toHaveBeenCalledTimes(1)
  }
})

it('dæmper og gendanner den oprindelige lydstyrke uden at røre en afsluttet afspiller', async () => {
  const player = { addListener:jest.fn(), play:jest.fn(), pause:jest.fn(), remove:jest.fn(),
    release:jest.fn(), volume:0.72 }
  ;(createAudioPlayer as jest.Mock).mockReturnValueOnce(player)
  const clip = playSpeech('file:///cache/test.mp3')
  expect(clip.duck(true)).toBe(true)
  clip.duck(true)
  expect(player.volume).toBeCloseTo(0.072)
  clip.duck(false)
  expect(player.volume).toBe(0.72)
  clip.cancel()
  expect(clip.duck(true)).toBe(false)
  expect(await clip.done).toBe(false)
})
