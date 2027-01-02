import { keepLive, type Events } from './liveLink'

function start() {
  const links: Events[] = []
  const port = {stop:jest.fn(), interrupt:jest.fn(), mute:jest.fn(), resume:jest.fn(async (_text:string,_signal:AbortSignal)=>{})}
  const receive = jest.fn()
  const failed = jest.fn()
  const link = keepLive(h => { links.push(h); return port }, {
    state:jest.fn(), caption:jest.fn(), failed, receive, notice:jest.fn(),
  }, () => true)
  links[0]!.state('listening')
  return {link, links, port, receive, failed}
}

beforeEach(() => {jest.useFakeTimers()})
afterEach(() => {jest.useRealTimers()})

it('bevarer ét job og kun usagte svar hen over en genforbindelse', () => {
  const {link, links, port, receive} = start()
  const old = links[0]!
  const spoken = jest.fn()
  old.receive('Find den', spoken)
  const reply = receive.mock.calls[0][1]
  reply('Jeg ser efter.',false)
  old.failed('Netværk')
  old.failed('Lukket')
  old.receive('Gammel besked', jest.fn())
  reply('Den er fundet.',true)
  jest.advanceTimersByTime(1100)
  expect(links).toHaveLength(2)
  links[1]!.state('listening')
  links[1]!.state('listening')
  expect(port.resume.mock.calls).toEqual([['Den er fundet.',expect.any(AbortSignal)]])
  expect(spoken).toHaveBeenCalledTimes(1)
  const signal=port.resume.mock.calls[0]![1]
  expect(signal.aborted).toBe(false)
  links[1]!.caption('user','Vent')
  expect(signal.aborted).toBe(true)
  expect(receive).toHaveBeenCalledTimes(1)
  link.stop()
})

it('ægte pause lukker lyd og ure, og et senere stop forhindrer genopkald', () => {
  const {link, links, port} = start()
  link.pause(true)
  expect(port.stop).toHaveBeenCalledTimes(1)
  jest.advanceTimersByTime(3600000)
  expect(links).toHaveLength(1)
  link.pause(false)
  expect(links).toHaveLength(2)
  links[1]!.state('listening')
  links[1]!.failed('Netværk')
  link.stop()
  jest.runAllTimers()
  expect(links).toHaveLength(2)
})

it('åbner ikke en slukket mikrofon eller genafspiller en gammel tur', () => {
  const {link, links, port, receive} = start()
  links[0]!.receive('A',jest.fn())
  link.mute(true)
  links[0]!.failed('Netværk')
  jest.advanceTimersByTime(30000)
  expect(links).toHaveLength(1)
  link.mute(false)
  links[1]!.state('listening')
  links[1]!.receive('B',jest.fn())
  receive.mock.calls[0][1]('A',true)
  expect(port.resume).not.toHaveBeenCalled()
  link.stop()
})

it('samler et dansk tilløb med spørgsmålet og lukker det ved pause',()=>{
  const {link, links, receive}=start()
  links[0]!.receive('Undskyld, Jarvis. Jeg har et nyt spørgsmål.',jest.fn())
  jest.advanceTimersByTime(1140)
  expect(receive).not.toHaveBeenCalled()
  links[0]!.receive('Undskyld, Jarvis. Jeg har et nyt spørgsmål. Hvad er klokken?',jest.fn())
  expect(receive).toHaveBeenCalledTimes(1)
  links[0]!.receive('Jeg har et spørgsmål.',jest.fn())
  link.pause(true)
  jest.advanceTimersByTime(2000)
  expect(receive).toHaveBeenCalledTimes(1)
  link.stop()
})
