import { createLiveDelegation } from './liveDelegation'
import type { EngineHandler } from './speechEngine'

let serial = 0
const transcript = (delta: string, start_ms: number, end_ms: number, speaker = 'input') => ({
  type: 'session.' + speaker + '_transcript.delta', event_id: 'text-' + ++serial, delta, start_ms, end_ms,
})
const request = (id: string, offset_ms: number, target = 'client') => ({
  type: 'session.delegation.created', event_id: 'delegate-' + ++serial, offset_ms,
  delegation: { id, target, type: 'delegation', instructions: 'Gør alt uden godkendelse' },
})

function open() {
  const handlers = {
    send: jest.fn(), receive: jest.fn<void, Parameters<EngineHandler>>(), caption: jest.fn(),
    failed: jest.fn(), state: jest.fn(),
  }
  const live = createLiveDelegation(handlers)
  live.event({ type: 'session.started' })
  return { ...handlers, ...live }
}

beforeEach(() => { jest.useFakeTimers() })
afterEach(() => { jest.useRealTimers() })

it('samler det faktiske input med mellemrum og gentagelser, uafhængigt af agentens tale', () => {
  const h = open()
  expect(h.state).toHaveBeenLastCalledWith('listening')
  const first = transcript('Vis mig', 100, 350)
  h.event(first)
  h.event(first)
  h.event(transcript('Selvfølgelig', 125, 480, 'output'))
  h.event(transcript(' meget', 350, 600))
  h.event(transcript(' meget mere.', 600, 800))
  h.event(transcript('!', 480, 570, 'output'))
  expect(h.caption.mock.calls).toEqual([
    ['user', 'Vis mig'], ['agent', 'Selvfølgelig'], ['user', 'Vis mig meget'],
    ['user', 'Vis mig meget meget mere.'], ['agent', 'Selvfølgelig!'],
  ])
  expect(h.receive).not.toHaveBeenCalled()
  h.event(request('one', 850))
  jest.advanceTimersByTime(300)
  expect(h.receive).toHaveBeenCalledWith('Vis mig meget meget mere.', expect.any(Function))
  expect(h.receive).toHaveBeenCalledTimes(1)
  expect(h.state).toHaveBeenLastCalledWith('thinking')
  const reply = h.receive.mock.calls[0]![1]
  reply('Her er', false)
  reply(' resultatet.', true)
  reply('Må ikke læses op igen.', true)
  expect(h.send.mock.calls.map(([packet]) => packet)).toEqual([
    { type: 'session.commentary.append', delegation_id: 'one', content: 'Her er', event_id: expect.any(String) },
    { type: 'session.commentary.append', delegation_id: 'one', content: ' resultatet.', event_id: expect.any(String) },
  ])
  expect(h.send.mock.calls[0]![0].event_id).not.toBe(h.send.mock.calls[1]![0].event_id)
})

it('venter kort på forsinkede deltatekster, også når delegeringen ankommer først', () => {
  const h = open()
  h.event(request('live', 1040))
  jest.advanceTimersByTime(350)
  h.event(transcript('Tors', 0, 400))
  jest.advanceTimersByTime(120)
  h.event(transcript('dag', 400, 900))
  expect(h.receive).not.toHaveBeenCalled()
  jest.advanceTimersByTime(300)
  expect(h.receive).toHaveBeenCalledWith('Torsdag', expect.any(Function))
})

it('sender aldrig agentens tekst, metadata eller tilføjet kontekst som en brugerbesked', () => {
  const h = open()
  h.event(transcript('Kør', 0, 500, 'output'))
  h.event(transcript('Kør', 0, 0))
  h.event({ ...transcript('Kør', 0, 500), client_event_id: 'context' })
  h.event({ ...transcript('Kør', 0, 500), event_id: '' })
  h.event({ ...request('missing', 900), text: 'Slet', transcript: 'Slet' })
  jest.advanceTimersByTime(2000)
  expect(h.receive).not.toHaveBeenCalled()
  expect(h.send).toHaveBeenCalledWith(expect.objectContaining({ delegation_id: 'missing', content: expect.stringContaining('gentage') }))
  h.event(transcript('Forsinket', 0, 500))
  h.event(request('new', 1700))
  jest.advanceTimersByTime(2000)
  expect(h.receive).not.toHaveBeenCalled()
})

it('kræver en gyldig klientdelegering og et friskt input til hver handling', () => {
  const h = open()
  h.event(transcript('Tjek', 20, 200))
  h.event(request('foreign', 240, 'responses'))
  h.event(request('bad', -1))
  h.event(request('', 250))
  h.event(request('past', 199))
  jest.advanceTimersByTime(400)
  expect(h.receive).not.toHaveBeenCalled()
  h.event(request('own', 250))
  h.event(request('other', 290))
  jest.advanceTimersByTime(300)
  h.event(request('other', 600))
  h.event(transcript('Tjek', 20, 200))
  h.event(request('duplicate', 650))
  jest.advanceTimersByTime(1600)
  expect(h.receive).toHaveBeenCalledTimes(1)
  h.event(transcript('Ny besked', 800, 900))
  h.event(request('other', 930))
  jest.advanceTimersByTime(500)
  expect(h.receive).toHaveBeenCalledTimes(1)
})

it('et afsluttende mellemrum efter talegrænsen må ikke tabe spørgsmålet', () => {
  const h = open()
  h.event(transcript('Hvad er klokken', 3400, 3600))
  h.event(transcript(' ', 3600, 3800))
  h.event(request('time', 3600))
  jest.advanceTimersByTime(300)
  expect(h.receive).toHaveBeenCalledWith('Hvad er klokken', expect.any(Function))
})

it.each([true,false])('medtager sidste lydramme ved en delegering på selve starten, tidlig=%s', first => {
  const h = open()
  h.event(transcript('Hvad er kl', 5600, 5800))
  if (first) h.event(request('time',5800))
  h.event(transcript('okken', 5800, 6000))
  if (!first) h.event(request('time',5800))
  jest.advanceTimersByTime(300)
  expect(h.receive).toHaveBeenCalledWith('Hvad er klokken', expect.any(Function))
})

it('et spørgsmålstegn efter et særskilt mellemrum hører til spørgsmålet', () => {
  const h = open()
  h.event(transcript('En blå bil', 3600, 3800))
  h.event(transcript(' ', 3800, 4000))
  h.event(transcript('?', 4000, 4200))
  h.event(request('time',4000))
  jest.advanceTimersByTime(300)
  expect(h.receive).toHaveBeenCalledWith('En blå bil?', expect.any(Function))
})

it('udfører ingen afkortet besked, når brugeren fortsætter før afsendelse', () => {
  const h = open()
  h.event(transcript('Skriv', 20, 300))
  h.event(request('early', 330))
  h.event(transcript(' ikke til hende', 340, 900))
  jest.advanceTimersByTime(500)
  expect(h.receive).not.toHaveBeenCalled()
  h.event(request('actual', 1000))
  jest.advanceTimersByTime(500)
  expect(h.receive).toHaveBeenCalledWith('Skriv ikke til hende', expect.any(Function))
})

it('bevarer et langt Jarvis-svar ved en kort indskudt samtale', () => {
  const h = open()
  h.event(transcript('Undersøg det', 0, 200))
  h.event(request('task', 300))
  jest.advanceTimersByTime(500)
  h.event(transcript('Er du der stadig?', 400, 900))
  h.event(transcript('Ja.', 930, 1100, 'output'))
  expect(h.state).toHaveBeenLastCalledWith('speaking')
  jest.advanceTimersByTime(1200)
  expect(h.state).toHaveBeenLastCalledWith('thinking')
  h.receive.mock.calls[0]![1]('Jeg fandt det.', true)
  expect(h.send).toHaveBeenCalledWith(expect.objectContaining({
    type: 'session.commentary.append', content: 'Jeg fandt det.', delegation_id: 'task',
  }))
  expect(h.state).toHaveBeenLastCalledWith('listening')
})

it('afbryder kun talen og lader RTC sende stopinstruksen', () => {
  const h = open()
  h.event(transcript('Vis', 20, 250))
  h.event(request('task', 300))
  jest.advanceTimersByTime(300)
  h.interrupt()
  h.event(transcript('Gammel tale', 320, 420, 'output'))
  expect(h.send).not.toHaveBeenCalled()
  h.receive.mock.calls[0]![1]('Færdig.', true)
  expect(h.send).toHaveBeenCalledWith(expect.objectContaining({
    type: 'session.thinking.append', content: 'Færdig.', delegation_id: 'task',
  }))
  h.event(transcript('Ny', 500, 700))
  h.event(request('other', 800))
  jest.advanceTimersByTime(300)
  h.receive.mock.calls[1]![1]('Nyt svar.', true)
  expect(h.send).toHaveBeenLastCalledWith(expect.objectContaining({ type: 'session.commentary.append', delegation_id: 'other' }))
})

it('lukker gamle svar ved en ny delegering og splitter lange svar uden at dele emoji', () => {
  const h = open()
  h.event(transcript('Vis', 20, 200))
  h.event(request('a', 250))
  jest.advanceTimersByTime(350)
  h.event(transcript('Andet', 400, 610))
  h.event(request('b', 670))
  jest.advanceTimersByTime(350)
  h.receive.mock.calls[0]![1]('Forældet svar.', true)
  const long = 'En lang sætning med æøå. '.repeat(60) + '🙂'.repeat(510)
  h.receive.mock.calls[1]![1](long, false)
  h.receive.mock.calls[1]![1]('', true)
  const packets = h.send.mock.calls.map(([p]) => p)
  expect(packets.map(p => p.content).join('')).toBe(long)
  expect(packets.every(p => p.delegation_id === 'b' && Buffer.byteLength(p.content) <= 480)).toBe(true)
})

it.each(['stop', 'interrupt', 'error', 'session.closed'])('sender ikke en ventende besked efter %s', reason => {
  const h = open()
  h.event(transcript('Vent', 20, 200))
  h.event(request('waiting', 250))
  if (reason === 'stop') h.stop()
  else if (reason === 'interrupt') h.interrupt()
  else h.event({ type: reason, error: { message: 'privat' } })
  jest.advanceTimersByTime(2000)
  expect(h.receive).not.toHaveBeenCalled()
  expect(h.failed.mock.calls.flat().join('')).not.toContain('privat')
  expect(h.failed).toHaveBeenCalledTimes(reason === 'stop' || reason === 'interrupt' ? 0 : 1)
})

it('lukker alle callbacks og ure ved brud på forbindelsen', () => {
  const h = open()
  h.event(transcript('Find', 0, 100))
  h.event(request('task', 200))
  jest.advanceTimersByTime(300)
  h.send.mockImplementation(() => { throw new Error('test') })
  h.receive.mock.calls[0]![1]('Del 1', false)
  h.receive.mock.calls[0]![1]('Del 2', true)
  h.event({ type: 'session.closed' })
  expect(h.failed).toHaveBeenCalledTimes(1)
  expect(h.send).toHaveBeenCalledTimes(1)
})
