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

it('lader mig skrive med slukket mikrofon og læser kun svaret op igen',async()=>{
  const {link,links,port,receive}=start()
  await link.mute(true)
  expect(link.write('  Hvornår?  ')).toBe(true)
  links[0]!.receive('Lyd fra rummet',jest.fn())
  expect(receive.mock.calls.map(x=>x[0])).toEqual(['Hvornår?'])
  receive.mock.calls[0][1]('På tirsdag.',true)
  await Promise.resolve()
  expect(port.resume.mock.calls[0]![0]).toBe('På tirsdag.')
  expect(link.repeat()).toBe(true)
  expect(port.resume.mock.calls.map(x=>x[0])).toEqual(['På tirsdag.','På tirsdag.'])
  expect(port.mute.mock.calls).toEqual([[true]])
  expect(receive).toHaveBeenCalledTimes(1)
  link.pause(true)
  expect(link.repeat()).toBe(false)
  expect(link.write('Vent')).toBe(false)
  link.stop()
})

it('bevarer en færdig baggrundsopgave under skærmskift uden at tænde mikrofonen',()=>{
  let foreground=true
  let endpoint!:Events
  const lines=jest.fn(),resume=jest.fn(async()=>{}),receive=jest.fn()
  const link=keepLive(h=>{endpoint=h;return {stop:jest.fn(),mute:jest.fn(),interrupt:jest.fn(),resume}},
    {state:jest.fn(),failed:jest.fn(),caption:jest.fn(),notice:jest.fn(),receive,lines},()=>foreground)
  endpoint.state('listening')
  endpoint.receive('Find tidspunktet',jest.fn())
  foreground=false
  link.pause(true)
  receive.mock.calls[0][1]('Klokken tre.',true)
  expect(resume).not.toHaveBeenCalled()
  foreground=true
  link.pause(false)
  endpoint.state('listening')
  expect(resume).toHaveBeenCalledWith('Klokken tre.',expect.any(AbortSignal))
  expect(lines.mock.calls.at(-1)[0].map((x:{text:string})=>x.text)).toEqual(['Find tidspunktet','Klokken tre.'])
  expect(receive).toHaveBeenCalledTimes(1)
  link.stop()
})

it('gør dansk gentagelse til oplæsning, aldrig en ekstra handling',()=>{
  const {link,links,port,receive}=start()
  links[0]!.receive('Undersøg det',jest.fn())
  receive.mock.calls[0][1]('Det er klart.',true)
  const playback=jest.fn()
  links[0]!.receive('Jarvis, gentag dit sidste svar.',playback)
  expect(port.resume).toHaveBeenCalledWith('Det er klart.',expect.any(AbortSignal))
  expect(receive).toHaveBeenCalledTimes(1)
  links[0]!.receive('Gentag søgningen i går',jest.fn())
  expect(receive.mock.calls[1][0]).toBe('Gentag søgningen i går')
  link.stop()
})

it('tillader en enkelt genforbindelse ved timeout på første opkald',()=>{
  const endpoints:Events[]=[]
  const failed=jest.fn()
  const link=keepLive(h=>{endpoints.push(h);return {stop:jest.fn(),mute:jest.fn(),interrupt:jest.fn(),resume:jest.fn()}},
    {state:jest.fn(),failed,caption:jest.fn(),notice:jest.fn(),receive:jest.fn()},()=>true)
  endpoints[0]!.failed('Forbindelsen tog for lang tid.',true)
  jest.advanceTimersByTime(1100)
  expect(endpoints).toHaveLength(2)
  endpoints[1]!.failed('Forbindelsen tog for lang tid.',true)
  expect(failed).toHaveBeenCalledTimes(1)
  link.stop()
})

it('genoptager med slukket mikrofon uden at hente en ny lydindgang',async()=>{
  const receive=jest.fn(),resume=jest.fn(async()=>{}),playback=jest.fn(()=>({resume}))
  const open=jest.fn((h:Events)=>({stop:jest.fn(),mute:jest.fn(),interrupt:jest.fn(),resume:jest.fn()}))
  const link=keepLive(open,{state:jest.fn(),failed:jest.fn(),caption:jest.fn(),notice:jest.fn(),receive,playback},()=>true)
  const h=open.mock.calls[0]![0]
  h.state('listening')
  h.receive('Hvornår?',jest.fn())
  await link.mute(true)
  link.pause(true)
  receive.mock.calls[0][1]('I morgen.',true)
  link.pause(false)
  expect(open).toHaveBeenCalledTimes(1)
  expect(resume).toHaveBeenCalledWith('I morgen.',expect.any(AbortSignal))
  expect(link.write('Hvad tid?')).toBe(true)
  expect(receive.mock.calls[1][0]).toBe('Hvad tid?')
  await link.mute(false)
  expect(open).toHaveBeenCalledTimes(2)
  link.stop()
})

it('går på pause efter længere udfald og kan vende tilbage til samme job',()=>{
  const open=jest.fn((h:Events)=>({stop:jest.fn(),mute:jest.fn(),interrupt:jest.fn(),resume:jest.fn()}))
  const receive=jest.fn(),failed=jest.fn(),hold=jest.fn(()=>link.pause(true))
  const link=keepLive(open,{state:jest.fn(),failed,caption:jest.fn(),notice:jest.fn(),receive,hold},()=>true)
  const h=open.mock.calls[0]![0]
  h.state('listening')
  h.receive('Find det',jest.fn())
  for(let i=0;i<6;i++){
    open.mock.calls[i]![0].failed('Netværk')
    jest.advanceTimersByTime(9000)
  }
  expect(hold).toHaveBeenCalledTimes(1)
  expect(failed).not.toHaveBeenCalled()
  receive.mock.calls[0][1]('Fandt det.',true)
  link.pause(false)
  open.mock.calls[6]![0].state('listening')
  expect(open.mock.results[6]!.value.resume).toHaveBeenCalledWith('Fandt det.',expect.any(AbortSignal))
  expect(receive).toHaveBeenCalledTimes(1)
  link.stop()
})

it('gentagelse midt i et opslag bevarer det senere resultat uden ny opgave',async()=>{
  const {link,links,port,receive}=start()
  const bridge=links[0]!,first=jest.fn(),second=jest.fn()
  bridge.receive('Find tidspunktet',first)
  const reply=receive.mock.calls[0][1]
  reply('Jeg ser efter.',false)
  bridge.receive('Sig det igen',second)
  await Promise.resolve()
  reply('Klokken tre.',true)
  expect(first.mock.calls).toEqual([['Jeg ser efter.',false]])
  expect(port.resume.mock.calls.map(x=>x[0])).toEqual(['Jeg ser efter.','Klokken tre.'])
  expect(receive).toHaveBeenCalledTimes(1)
  link.stop()
})
