import { act, renderHook } from '@testing-library/react-native'
import { Alert } from 'react-native'
import { STANDARD } from '../lib/chatSettings'
import { useVoiceTurn } from './useVoiceTurn'
import type { VoiceStreamDeps } from '../lib/useVoiceConversation'

jest.mock('../lib/useVoiceConversation', () => ({ useVoiceConversation: (_config: unknown, deps: unknown) => deps }))
jest.mock('../lib/chatSettings', () => ({
  STANDARD: {}, gemIndstillinger: jest.fn(), tilStreamFelter: (_cfg: unknown, code: boolean) => ({ mode: code ? 'code' : 'chat' }),
}))

type Options = Parameters<typeof useVoiceTurn>[0]
const send = jest.fn()
const draft = jest.fn()
const create = jest.fn()
const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
const options = (mode: 'chat' | 'code'): Options => ({
  config, settings: STANDARD, mode, create, draft, busy: false, blocked: false, offline: false,
  sessions: { activeId: 'session', activeSession: { id: 'session', kind: mode } } as Options['sessions'],
  stream: { send, hasPendingSend: () => false, ejerSession: 'session',
    state: { status: 'done', activeRunId: 'old', blocks: [] },
    completed: { runId: 'old', text: 'Tidligere svar' },
  } as unknown as Options['stream'],
})
const useProbe = (opts: Options) => useVoiceTurn(opts) as unknown as VoiceStreamDeps

beforeEach(() => {
  jest.clearAllMocks()
  jest.spyOn(Alert, 'alert').mockImplementation(() => {})
})
afterEach(() => { jest.restoreAllMocks() })

it.each(['chat', 'code'] as const)('lægger tale i skrivefeltet ved igangværende %s uden afbrydelse eller automatisk send', async mode => {
  const opts = options(mode)
  const hook = await renderHook(() => useProbe({ ...opts, busy: true }))
  const receipt = await hook.result.current.sendMessage('Vent')
  expect(receipt).toMatchObject({ draft: true })
  expect(draft).toHaveBeenCalledWith('Vent')
  expect(Alert.alert).toHaveBeenCalledTimes(1)
  expect(send).not.toHaveBeenCalled()
  expect(create).not.toHaveBeenCalled()
})

it.each(['chat', 'code'] as const)('kobler %s til kvittering fra egen besked og sender kun én gang', async mode => {
  const opts = options(mode)
  const hook = await renderHook(() => useProbe(opts))
  const pending = hook.result.current.sendMessage('Hej')
  expect(send).toHaveBeenCalledWith(config, 'session', 'Hej', expect.objectContaining({ mode }))
  send.mock.calls[0][3].onAccepted('new')
  await expect(pending).resolves.toEqual({ runId: 'new' })
  expect(send).toHaveBeenCalledTimes(1)
  expect(draft).not.toHaveBeenCalled()
})

it('giver hverken Desk-adgang eller oplæsning fra en tidligere samtale', async () => {
  const opts = options('code')
  opts.sessions.activeId = null
  const hook = await renderHook(() => useProbe(opts))
  expect(hook.result.current.completed).toBeNull()
  expect(hook.result.current.runId).toBeNull()
  expect(await hook.result.current.sendMessage('Kør')).toMatchObject({ draft: true })
  expect(create).not.toHaveBeenCalled()
  expect(send).not.toHaveBeenCalled()
})

it('sender aldrig en transskription efter lukning under oprettelse af første chat', async () => {
  const opts = options('chat')
  opts.sessions.activeId = null
  const controller = new AbortController()
  let complete!: (session: { id: string }) => void
  create.mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))
  const hook = await renderHook(() => useProbe(opts))
  const pending = hook.result.current.sendMessage('Ny', controller.signal)
  await act(async () => { controller.abort() })
  complete({ id: 'new' })
  await expect(pending).rejects.toThrow('Afbrudt')
  expect(send).not.toHaveBeenCalled()
  expect(draft).not.toHaveBeenCalled()
})

it('en manglende kvittering bliver ikke til et automatisk gensend', async () => {
  const opts = options('chat')
  const hook = await renderHook(() => useProbe(opts))
  const pending = hook.result.current.sendMessage('Kun én gang')
  send.mock.calls[0][3].onRejected(new Error('mangler kvittering'))
  await expect(pending).rejects.toThrow('mangler kvittering')
  expect(send).toHaveBeenCalledTimes(1)
  expect(draft).not.toHaveBeenCalled()
})
