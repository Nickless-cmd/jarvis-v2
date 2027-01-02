import { act, renderHook } from '@testing-library/react-native'
import { Alert } from 'react-native'
import { STANDARD, tilStreamFelter } from '../lib/chatSettings'
import { useEngineTurn } from './useEngineTurn'
import type { Options } from './useVoiceTurn'

jest.mock('../lib/apiClient', () => ({ apiFetch: jest.fn() }))
const { apiFetch } = jest.requireMock('../lib/apiClient') as { apiFetch: jest.Mock }
const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
const send = jest.fn()
const stop = jest.fn()
const reply = jest.fn()
const draft = jest.fn()
const onDraft = jest.fn()
const create = jest.fn()

const options = (mode: Options['mode'] = 'chat'): Options => ({
  config, settings: { ...STANDARD, thinkingMode: 'deep' }, mode, create, draft, onDraft,
  busy: false, blocked: false, offline: false,
  sessions: { activeId: 'session', activeSession: { id: 'session', kind: mode } } as Options['sessions'],
  stream: { send, stop, hasPendingSend: () => false, ejerSession: 'session',
    state: { status: 'done', activeRunId: 'old', blocks: [] },
    completed: { runId: 'old', text: 'Tidligere svar' },
  } as unknown as Options['stream'],
})

function working(o: Options, text: string, runId = 'own'): Options {
  return { ...o, busy: true, stream: { ...o.stream, completed: null,
    state: { ...o.stream.state, activeRunId: runId, status: 'working', blocks: [
      { type: 'thinking', thinking: 'Privat' },
      { type: 'tool_use', name: 'værktøj', id: 'id', input: {}, result: 'Privat' },
      { type: 'text', text },
    ] },
  } }
}

function done(o: Options, text: string, runId = 'own'): Options {
  return { ...o, busy: false, stream: { ...o.stream, completed: {runId, text},
    state: { ...o.stream.state, activeRunId: runId, status: 'done', blocks: [] },
  } }
}

const open = (initialProps: Options) => renderHook(useEngineTurn, { initialProps })
const accept = async (index = 0) => {
  await act(async () => { send.mock.calls[index][3].onAccepted('own') })
}

beforeEach(() => {
  jest.clearAllMocks()
  jest.spyOn(Alert, 'alert').mockImplementation(() => {})
})
afterEach(() => {
  expect(stop).not.toHaveBeenCalled()
  jest.restoreAllMocks()
  jest.useRealTimers()
})

it.each(['chat', 'code'] as const)('sender én gang med samtalens indstillinger i %s og lukker på sidste delta', async mode => {
  const o = options(mode)
  const { result, rerender } = await open(o)
  const api = result.current
  api.receive(' Hej ', reply)
  api.receive('Hej', reply)
  expect(send).toHaveBeenCalledTimes(1)
  expect(send).toHaveBeenCalledWith(config, 'session', 'Hej', expect.objectContaining(tilStreamFelter(o.settings, mode === 'code')))
  await accept()
  await rerender(working(o, 'Et andet svar fra en anden samtale.', 'foreign'))
  expect(reply).not.toHaveBeenCalled()
  const first = 'Jeg har **fundet** [stedet](https://example.org) her.'
  await rerender(working(o, first + ' H'))
  expect(result.current).toBe(api)
  expect(reply.mock.calls).toEqual([['Jeg har fundet stedet her.', false]])
  await rerender(working(o, first + ' Her er'))
  await rerender(done(o, first + ' Her er det.'))
  await rerender(done(o, first + ' Her er det.'))
  expect(reply.mock.calls).toEqual([['Jeg har fundet stedet her.', false], [' Her er det.', true]])
})

it('gemmer den sidste delta, også når afslutning og kvittering kommer i samme frame', async () => {
  const o = options()
  const { result, rerender } = await open(o)
  result.current.receive('Spørgsmål', reply)
  await rerender(done(o, '**Ja**.'))
  expect(reply).not.toHaveBeenCalled()
  await accept()
  expect(reply.mock.calls).toEqual([['Ja.', true]])
})

it('læser en ny runde efter et værktøj, aldrig privat tænkning, kode eller en gentaget del', async () => {
  const o = options('code')
  const { result, rerender } = await open(o)
  result.current.receive('Tjek koden', reply)
  await accept()
  const first = 'Jeg undersøger din kode nu.'
  await rerender(working(o, first))
  await rerender(working(o, 'Jeg undersøger'))
  await rerender(working(o, first))
  await rerender(working(o, '~~~ts\nprivat\n'))
  await rerender(done(o, '~~~ts\nprivat\n~~~\nDet virker.'))
  expect(reply.mock.calls).toEqual([[first, false], [' Det virker.', true]])
})

it('afslutter med en tom pakke, hvis alt allerede er sagt, også ved gentaget tale-id', async () => {
  const o = options()
  const { result, rerender } = await open(o)
  const next = jest.fn()
  result.current.receive('Hej', reply)
  result.current.receive('Hej', next)
  await accept()
  const text = 'Her har du et længere svar.'
  await rerender(working(o, text))
  await rerender(done(o, text))
  expect(send).toHaveBeenCalledTimes(1)
  expect(reply).not.toHaveBeenCalled()
  expect(next.mock.calls).toEqual([[text, false], ['', true]])
})

it.each(['chat','code'] as const)('svarer i %s mens værktøjet arbejder og afleverer resultatet én gang', async mode => {
  const o = options(mode)
  const {result,rerender} = await open(o)
  result.current.receive('Undersøg det',reply)
  await accept()
  expect(send.mock.calls[0][3].voiceMode).toBe(true)
  await rerender(working(o,'','inner'))
  const next=jest.fn()
  apiFetch.mockResolvedValueOnce({session_id:'session',run_id:'own',text:'Første replik.'})
  await act(async()=>result.current.receive('Hvordan går det ellers?',next))
  expect(apiFetch).toHaveBeenCalledWith(config,'/chat/voice/reply',expect.objectContaining({
    method:'POST',body:{session_id:'session',run_id:'own',message:'Hvordan går det ellers?'},
  }))
  expect(next).toHaveBeenCalledWith('Første replik.',false)
  const last=jest.fn()
  let finish!: (v:unknown)=>void
  apiFetch.mockReturnValueOnce(new Promise(resolve=>{finish=resolve}))
  await act(async()=>result.current.receive('Og i morgen?',last))
  send.mock.calls[0][3].onVoiceAnswer('Opslaget er klar.')
  expect(last).not.toHaveBeenCalled()
  await act(async()=>finish({session_id:'session',run_id:'own',text:'Næste replik.'}))
  expect(last.mock.calls).toEqual([['Næste replik.',false],[' Opslaget er klar.',true]])
  expect(send).toHaveBeenCalledTimes(1)
  expect(reply).not.toHaveBeenCalled()
  expect(draft).not.toHaveBeenCalled()
})

it('giver kun den nyeste afbrydelse ordet, når et andet arbejde er færdigt', async () => {
  const o = options()
  const { result, rerender } = await open(o)
  result.current.receive('Start', reply)
  await accept()
  const next = jest.fn()
  result.current.reset() // The new call did not start the existing job.
  await rerender(working(o, 'Kort'))
  result.current.receive('Vent', reply)
  result.current.receive('Hvornår?', next)
  expect(send).toHaveBeenCalledTimes(1)
  await rerender({ ...done(o, 'Gammelt svar'), busy: true })
  expect(send).toHaveBeenCalledTimes(1)
  await rerender(done(o, 'Gammelt svar'))
  expect(send).toHaveBeenCalledTimes(2)
  expect(send.mock.calls[1][2]).toBe('Hvornår?')
  await act(async () => { send.mock.calls[1][3].onAccepted('next') })
  await rerender(done(o, 'I morgen.', 'next'))
  expect(reply).not.toHaveBeenCalled()
  expect(next.mock.calls).toEqual([['I morgen.', true]])
})

it.each(['code', 'approval', 'offline', 'blocked', 'fuldt'])('bevarer en besked som kladde ved %s', async why => {
  const o = working(options(why === 'code' ? 'code' : 'chat'), 'Arbejder')
  if (why === 'approval') o.stream.approval = { approvalId: 'question' } as Options['stream']['approval']
  if (why === 'offline') o.offline = true
  if (why === 'blocked') o.blocked = true
  if (why === 'fuldt') o.settings.vaerktoejer = 'fuldt'
  const { result, rerender } = await open(o)
  await act(async () => result.current.receive('Vent', reply))
  await rerender(done(o, 'Færdig'))
  expect(send).not.toHaveBeenCalled()
  expect(draft).toHaveBeenCalledWith('Vent')
  expect(onDraft).toHaveBeenCalledTimes(1)
  expect(Alert.alert).toHaveBeenCalledTimes(1)
  expect(reply).toHaveBeenCalledWith(expect.any(String), true)
})

it.each(['reset', 'unmount', 'session', 'timeout'])('rydder en ventende besked ved %s', async why => {
  jest.useFakeTimers()
  const o = options()
  const hook = await open(working(o, 'Arbejder'))
  hook.result.current.receive('Vent', reply)
  if (why === 'reset') hook.result.current.reset()
  if (why === 'unmount') await hook.unmount()
  if (why === 'session') await hook.rerender({ ...o, sessions: { ...o.sessions, activeId: 'new' } })
  await act(async () => { jest.advanceTimersByTime(16000) })
  if (why !== 'unmount') await hook.rerender(done(o, 'Færdig'))
  expect(send).not.toHaveBeenCalled()
  expect(draft).toHaveBeenCalledTimes(why === 'timeout' ? 1 : 0)
  expect(reply).toHaveBeenCalledTimes(why === 'timeout' ? 1 : 0)
})

it('genopliver aldrig en tur efter reset før kvittering', async () => {
  const o = options()
  const { result, rerender } = await open(o)
  result.current.receive('Start', reply)
  result.current.reset()
  await accept()
  await rerender(done(o, 'Forældet svar'))
  expect(reply).not.toHaveBeenCalled()
  expect(send).toHaveBeenCalledTimes(1)
})

it('sender aldrig til en manglende session og opretter ingen ny', async () => {
  const o = options()
  o.sessions.activeId = null
  const { result } = await open(o)
  result.current.receive('Start', reply)
  expect(create).not.toHaveBeenCalled()
  expect(send).not.toHaveBeenCalled()
  expect(reply).toHaveBeenCalledWith(expect.any(String), true)
})

it('lægger en ventende besked i skrivefeltet, hvis et værktøj beder om lov', async () => {
  const o = working(options(), 'Arbejder')
  const { result, rerender } = await open(o)
  result.current.receive('Næste', reply)
  const approval = { approvalId: 'question', sessionId: 'session' } as Options['stream']['approval']
  await rerender({ ...o, stream: { ...o.stream, approval } })
  await rerender(done(o, 'Færdig'))
  expect(send).not.toHaveBeenCalled()
  expect(draft).toHaveBeenCalledWith('Næste')
  expect(onDraft).toHaveBeenCalledTimes(1)
})

it.each(['error', 'idle', 'interrupted'] as const)('afslutter ved %s uden at genoptage det gamle svar', async status => {
  const o = options()
  const { result, rerender } = await open(o)
  result.current.receive('Spørgsmål', reply)
  await accept()
  const active = working(o, '<think>Privat tænkning, som ingen skal høre.')
  await rerender(active)
  await rerender({ ...active, stream: { ...active.stream, state: { ...active.stream.state, status } } })
  await rerender(done(o, 'Forældet svar'))
  expect(reply.mock.calls).toEqual([['', true]])
})

it('sender aldrig en tvetydig fejl som ny besked', async () => {
  const { result, rerender } = await open(options())
  result.current.receive('Prøv', reply)
  await act(async () => { send.mock.calls[0][3].onRejected(new Error('Ingen kvittering')) })
  await rerender(done(options(), 'Svar'))
  expect(send).toHaveBeenCalledTimes(1)
  expect(reply.mock.calls).toEqual([['Tjek i samtalen, om beskeden kom frem.', true]])
})

it('deler store svar op og afslutter inden broens grænse', async () => {
  const o = options()
  const { result, rerender } = await open(o)
  result.current.receive('Fortæl', reply)
  await accept()
  await rerender(done(o, 'a'.repeat(4095) + '🙂' + 'ord '.repeat(16000)))
  const chunks = reply.mock.calls.map(([chunk]) => chunk as string)
  expect(chunks[0]).toHaveLength(4095)
  expect(chunks[1]?.startsWith('🙂')).toBe(true)
  expect(chunks.every(text => text.length <= 4096)).toBe(true)
  expect(chunks.join('').length).toBeLessThan(64000)
  expect(reply.mock.calls.filter(([,final]) => final)).toHaveLength(1)
  expect(reply).toHaveBeenLastCalledWith(expect.stringContaining('Resten kan du læse i samtalen.'), true)
})

it('bevarer det kvitterede svar når indre run-id afviger fra det ydre',async()=>{
  const opts=options()
  const hook=await open(opts)
  hook.result.current.receive('Hej',reply)
  await accept()
  await hook.rerender(working(opts,'Hej','inner'))
  const answer=send.mock.calls[0][3].onVoiceAnswer
  answer('Hej igen!')
  await hook.rerender(done(opts,'Hej igen!','inner'))
  answer('Gammelt svar')
  expect(reply.mock.calls).toEqual([['Hej igen!',true]])
})

it.each(['chat','code'] as const)('venter i %s gennem langsom kvittering, id-skift og værktøjskald',async mode=>{
  jest.useFakeTimers()
  const opts=options(mode)
  const hook=await open(opts)
  hook.result.current.receive('Undersøg det',reply)
  await act(async()=>{jest.advanceTimersByTime(18000)})
  expect(reply).not.toHaveBeenCalled()
  await accept()
  await hook.rerender(working(opts,'','inner'))
  await act(async()=>{jest.advanceTimersByTime(75000)})
  expect(reply).not.toHaveBeenCalled()
  const finish=send.mock.calls[0][3].onVoiceAnswer
  finish('Jeg har fundet det.')
  expect(reply.mock.calls).toEqual([['Jeg har fundet det.',true]])
  expect(send).toHaveBeenCalledTimes(1)
})

it('et sent svar bliver tavst efter afbrydelse',async()=>{
  jest.useFakeTimers()
  const hook=await open(options())
  hook.result.current.receive('Første',reply)
  await accept()
  const late=send.mock.calls[0][3].onVoiceAnswer
  await act(async()=>{jest.advanceTimersByTime(24000)})
  hook.result.current.reset()
  late('Forsinket svar')
  expect(reply).not.toHaveBeenCalled()
})

it.each(['chat','code'] as const)('holder forbindelsen til en langsom opgave ved et livstegn i %s', async mode => {
  const o = options(mode)
  const {result,rerender} = await open(o)
  result.current.receive('Find det seneste svar',reply)
  await accept()
  await rerender(working(o,''))
  const next = jest.fn()
  result.current.receive('Jarvis, er du der stadig?',next)
  expect(next).toHaveBeenCalledWith(expect.stringContaining('Jeg er her'),false)
  expect(draft).not.toHaveBeenCalled()
  expect(send).toHaveBeenCalledTimes(1)
  await rerender(done(o,'Nu har jeg fundet det.'))
  expect(next).toHaveBeenLastCalledWith('Nu har jeg fundet det.',true)
  expect(reply).not.toHaveBeenCalled()
})

it('bevarer begge taleture når det nye spørgsmål kommer før kvitteringen',async()=>{
  const o=options()
  const {result,rerender}=await open(o)
  const next=jest.fn()
  apiFetch.mockResolvedValueOnce({session_id:'session',run_id:'own',text:'Det kan vi godt.'})
  result.current.receive('Undersøg det',reply)
  await rerender(working(o,''))
  result.current.receive('Kan vi tale videre imens?',next)
  await accept()
  expect(next).toHaveBeenCalledWith('Det kan vi godt.',false)
  await rerender(done(o,'Nu er jeg færdig.'))
  expect(next).toHaveBeenLastCalledWith(' Nu er jeg færdig.',true)
  expect(reply).not.toHaveBeenCalled()
  expect(send).toHaveBeenCalledTimes(1)
})
