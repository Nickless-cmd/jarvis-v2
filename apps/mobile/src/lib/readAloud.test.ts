import { act, renderHook, waitFor } from '@testing-library/react-native'
import { createAudioPlayer, setAudioModeAsync } from 'expo-audio'
import { deleteAsync } from 'expo-file-system/legacy'
import * as Speech from 'expo-speech'
import { readAloud, stopReading } from './readAloud'
import { synthesizeTtsToFile } from './voiceApi'
import { useSpeechPlayer } from './useSpeechPlayer'

jest.mock('./voiceApi', () => ({ synthesizeTtsToFile: jest.fn() }))
jest.mock('expo-speech', () => ({ speak: jest.fn(), stop: jest.fn(async () => {}) }))

const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
const synth = jest.mocked(synthesizeTtsToFile)
const file = (id: string) => ({ uri: 'file:///cache/' + id + '.mp3', provider: 'elevenlabs' })
beforeEach(() => {
  jest.clearAllMocks()
  synth.mockReset()
  synth.mockResolvedValue(file('default'))
})
afterEach(stopReading)

it('afbryder syntese ved nyt tryk og sletter et forsinket svar uden afspilning', async () => {
  let complete!: (f: ReturnType<typeof file>) => void
  synth.mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))
  const first = jest.fn()
  const second = jest.fn()
  const previous = readAloud(config, 'Første', first)
  const next = readAloud(config, 'Næste', second)
  expect(synth.mock.calls[0]?.[2]?.aborted).toBe(true)
  expect(await previous).toBe('none')
  complete(file('old'))
  expect(await next).toBe('jarvis')
  await waitFor(() => expect(second).toHaveBeenCalledTimes(1))
  expect(first).toHaveBeenCalledTimes(1)
  expect(createAudioPlayer).toHaveBeenCalledTimes(1)
  expect(deleteAsync).toHaveBeenCalledWith(file('old').uri, { idempotent: true })
  expect(setAudioModeAsync).toHaveBeenCalledWith(expect.objectContaining({ shouldRouteThroughEarpiece: false }))
})

it('kalder den danske reserve og viser enhed ved dekoderfejl', async () => {
  const end = jest.fn()
  const provider = jest.fn()
  ;(createAudioPlayer as jest.Mock).mockImplementationOnce(() => { throw new Error('decoder') })
  await readAloud(config, '**Vejret** er dejligt.', end, provider)
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith('Vejret er dejligt.', expect.objectContaining({ language: 'da-DK' })))
  expect(provider).toHaveBeenLastCalledWith('device')
  stopReading()
  jest.mocked(Speech.speak).mock.calls[0]?.[1]?.onDone?.()
  expect(end).toHaveBeenCalledTimes(1)
  expect(Speech.stop).toHaveBeenCalledTimes(1)
})

it('henter næste replik under afspilningen og rydder begge filer ved stop', async () => {
  const end = jest.fn()
  synth.mockResolvedValueOnce(file('first')).mockResolvedValueOnce(file('ahead'))
  const remove = jest.fn()
  ;(createAudioPlayer as jest.Mock).mockReturnValueOnce({ play: jest.fn(), addListener: jest.fn(), remove })
  const hook = await renderHook(() => useSpeechPlayer(config, end))
  await act(async () => hook.result.current.enqueue('Første'))
  await waitFor(() => expect(hook.result.current.provider).toBe('elevenlabs'))
  await act(async () => hook.result.current.enqueue('Næste'))
  expect(synth).toHaveBeenCalledTimes(2)
  expect(createAudioPlayer).toHaveBeenCalledTimes(1)
  await act(async () => hook.result.current.stop())
  expect(hook.result.current.provider).toBe('')
  expect(hook.result.current.speaking).toBe(false)
  expect(remove).toHaveBeenCalledTimes(1)
  expect(deleteAsync).toHaveBeenCalledTimes(2)
  expect(Speech.speak).not.toHaveBeenCalled()
  expect(end).not.toHaveBeenCalled()
  await act(async () => { hook.result.current.enqueue('Ny'); hook.result.current.finish() })
  await waitFor(() => expect(end).toHaveBeenCalledTimes(1))
  await act(async () => hook.result.current.finish())
  expect(end).toHaveBeenCalledTimes(1)
})

it('bevarer slutningen af lange svar uden at læse kode eller URL op', async () => {
  const end = jest.fn()
  const text = 'En lang sætning med flere danske ord. '.repeat(146) +
    '\n~~~python\nprivate_code()\n~~~\nSe [afslutningen](https://example.org).'
  await readAloud(config, text, end)
  await waitFor(() => expect(end).toHaveBeenCalledTimes(1))
  const spoken = synth.mock.calls.map(args => args[1]).join(' ')
  expect(spoken).toMatch(/afslutningen/)
  expect(spoken).not.toMatch(/private_code|example.org/)
  expect(synth.mock.calls[0]?.[1].length).toBeLessThanOrEqual(260)
})

it('falder tilbage én gang for resten af et svar og prøver Jarvis igen ved næste', async () => {
  synth.mockRejectedValueOnce(new Error('offline'))
  jest.mocked(Speech.speak).mockImplementation((_text, options) => { options?.onDone?.() })
  const end = jest.fn()
  const provider = jest.fn()
  await readAloud(config, 'Det er en lang sætning til oplæsning. '.repeat(24), end, provider)
  await waitFor(() => expect(end).toHaveBeenCalledTimes(1))
  expect(provider).toHaveBeenCalledTimes(1)
  expect(provider).toHaveBeenCalledWith('device')
  expect(synth).toHaveBeenCalledTimes(1)
  expect(await readAloud(config, 'Nyt svar', end)).toBe('jarvis')
  expect(synth).toHaveBeenCalledTimes(2)
})
