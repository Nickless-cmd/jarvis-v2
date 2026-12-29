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
