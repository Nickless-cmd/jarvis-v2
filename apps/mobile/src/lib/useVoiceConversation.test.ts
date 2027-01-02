import { NativeModules } from 'react-native'
import { act, renderHook, waitFor } from '@testing-library/react-native'
import * as audio from 'expo-audio'
import { useVoiceConversation } from './useVoiceConversation'
import type { ApiConfig } from './types'

jest.mock('./voiceApi', () => ({
  transcribeAudio: jest.fn(async () => ({ status: 'ok', text: 'hej Jarvis' })),
  synthesizeTtsToFile: jest.fn(async () => ({ uri: 'file:///tts.mp3', provider: 'elevenlabs' })),
}))

const config = { apiBaseUrl: 'https://api.example.test', authToken: 'tok' } as ApiConfig
const deps = { status: 'idle', blocks: [], sendMessage: jest.fn(), extractText: () => '' }

/** Optager der tager tid at komme op — som en rigtig mikrofon gør. */
function slowRecorder(prepareMs = 30) {
  const rec = {
    uri: 'file:///cache/utterance.m4a',
    prepareToRecordAsync: jest.fn(() => new Promise<void>((r) => setTimeout(r, prepareMs))),
    record: jest.fn(),
    stop: jest.fn(async () => undefined),
  }
  ;(audio.useAudioRecorder as jest.Mock).mockReturnValue(rec)
  return rec
}

// clearAllMocks rydder KALDENE, men ikke svar sat med mockResolvedValue. En
// test der satte «tom transskription» lod den stå og forurenede de næste.
// Hver test begynder derfor fra den samme kendte tilstand.
beforeEach(() => {
  jest.clearAllMocks()
  const api = jest.requireMock('./voiceApi') as {
    transcribeAudio: jest.Mock; synthesizeTtsToFile: jest.Mock
  }
  api.transcribeAudio.mockResolvedValue({ status: 'ok', text: 'hej Jarvis' })
  api.synthesizeTtsToFile.mockResolvedValue({ uri: 'file:///tts.mp3', provider: 'elevenlabs' })
})

describe('hænderfri optagelse', () => {
  // Fejlen: knappen blev sluppet FØR optageren var oppe. stopListening spurgte
  // React' tilstand, som stadig stod på 'idle', og gjorde derfor ingenting —
  // mikrofonen kørte videre bag et overlay der sagde «Lytter…». Et hurtigt
  // tryk er den mest almindelige måde at trykke på en knap.
  it('stopper optagelsen selv når knappen slippes før mikrofonen er oppe', async () => {
    const rec = slowRecorder(40)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => {
      const started = result.current.startListening()
      result.current.stopListening()   // sluppet med det samme
      await started
    })

    await waitFor(() => expect(rec.stop).toHaveBeenCalled())
    expect(result.current.state).not.toBe('listening')
    expect(result.current).not.toHaveProperty('setMode')
  })

  it('et normalt hold optager og sender lyden videre', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))

    await act(async () => { await result.current.startListening() })
    expect(rec.record).toHaveBeenCalled()
    expect(result.current.state).toBe('listening')

    await act(async () => { await result.current.stopListening() })
    expect(rec.stop).toHaveBeenCalled()
    expect(deps.sendMessage).toHaveBeenCalledWith('hej Jarvis')
  })

  // Uden denne vagt ville et dobbelt-tryk starte optager nummer to oven i den
  // første, og den første ville aldrig blive stoppet.
  it('starter ikke en optagelse oven i en der kører', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.startListening() })
    expect(rec.record).toHaveBeenCalledTimes(1)
  })

  // Stilhed og en tom optagelse er to forskellige ting. Serveren ved hvilken
  // af dem det var; uden denne skelnen ville begge hedde «Jeg hørte ikke noget»
  // og en ægte fejl ville se ud som om man bare havde tiet.
  it('skelner en ubrugelig optagelse fra at man tav', async () => {
    slowRecorder(0)
    const api = jest.requireMock('./voiceApi') as { transcribeAudio: jest.Mock }
    api.transcribeAudio.mockResolvedValueOnce({ status: 'error', text: '', error: 'empty audio' })
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })
    expect(result.current.problem).toMatch(/empty audio/)

    api.transcribeAudio.mockResolvedValueOnce({ status: 'ok', text: '   ' })
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })
    expect(result.current.problem).toMatch(/hørte ikke noget/)
  })

  it('siger hvorfor når mikrofonen er nægtet — i stedet for bare at gå i stå', async () => {
    slowRecorder(0)
    ;(audio.requestRecordingPermissionsAsync as jest.Mock).mockResolvedValueOnce({ granted: false })
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })
    expect(result.current.problem).toMatch(/mikrofonen/i)
    expect(result.current.state).toBe('idle')
  })
})

describe('svaret bliver talt', () => {
  const text = (blocks: { type?: string; text?: string }[]) =>
    blocks.filter((b) => b.type === 'text').map((b) => b.text || '').join(' ').trim()

  /** Klienten rydder blokkene i SAMME opdatering som status bliver 'done' —
   *  svaret flyttes over i den persisterede historik. Læser man først dér, er
   *  der intet tilbage, og stemmen tier mens svaret står i chatten. */
  function play(statuses: { status: string; blocks: { type: string; text: string }[] }[]) {
    const api = jest.requireMock('./voiceApi') as { synthesizeTtsToFile: jest.Mock }
    return { api, statuses }
  }

  it('taler svaret selv om blokkene ryddes i samme øjeblik som status bliver done', async () => {
    slowRecorder(0)
    const { api } = play([])
    let live: { status: string; blocks: { type: string; text: string }[] } =
      { status: 'idle', blocks: [] }
    const d = {
      get status() { return live.status },
      get blocks() { return live.blocks as never },
      sendMessage: jest.fn(),
      extractText: text as never,
    }
    const { result, rerender } = await renderHook(() => useVoiceConversation(config, d))

    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })
    expect(d.sendMessage).toHaveBeenCalledWith('hej Jarvis')

    live = { status: 'working', blocks: [{ type: 'text', text: 'Ja, det kan jeg godt.' }] }
    await act(async () => { rerender({}) })
    // Præcis som klienten gør det: status og tømning i ÉN opdatering.
    live = { status: 'done', blocks: [] }
    await act(async () => { rerender({}) })

    await waitFor(() => expect(api.synthesizeTtsToFile).toHaveBeenCalled())
    expect(api.synthesizeTtsToFile.mock.calls[0][1]).toContain('Ja, det kan jeg godt.')
  })

  // Et afbrudt run efterlod før stemmen ventende for evigt — og NÆSTE svar
  // ville så blive talt i stedet for dette.
  it('bliver ikke hængende når et run afbrydes', async () => {
    slowRecorder(0)
    const api = jest.requireMock('./voiceApi') as { synthesizeTtsToFile: jest.Mock }
    let live: { status: string; blocks: { type: string; text: string }[] } =
      { status: 'idle', blocks: [] }
    const d = {
      get status() { return live.status },
      get blocks() { return live.blocks as never },
      sendMessage: jest.fn(),
      extractText: text as never,
    }
    const { result, rerender } = await renderHook(() => useVoiceConversation(config, d))
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })

    live = { status: 'working', blocks: [{ type: 'text', text: 'Halvt svar' }] }
    await act(async () => { rerender({}) })
    live = { status: 'interrupted', blocks: [] }
    await act(async () => { rerender({}) })

    await waitFor(() => expect(api.synthesizeTtsToFile).toHaveBeenCalled())
    expect(api.synthesizeTtsToFile.mock.calls[0][1]).toContain('Halvt svar')
  })
})

describe('oplæsning mens svaret skrives', () => {
  const text = (blocks: { type?: string; text?: string }[]) =>
    blocks.filter((b) => b.type === 'text').map((b) => b.text || '').join(' ').trim()

  function live() {
    let cur: { status: string; blocks: { type: string; text: string }[] } =
      { status: 'idle', blocks: [] }
    const d = {
      get status() { return cur.status },
      get blocks() { return cur.blocks as never },
      sendMessage: jest.fn(),
      extractText: text as never,
    }
    return { d, set: (status: string, t: string) => { cur = { status, blocks: t ? [{ type: 'text', text: t }] : [] } } }
  }

  // Kernen i ønsket: han skal begynde at læse op MENS han skriver, ikke først
  // når hele svaret står færdigt.
  it('siger første sætning før svaret er færdigt', async () => {
    slowRecorder(0)
    const api = jest.requireMock('./voiceApi') as { synthesizeTtsToFile: jest.Mock }
    const { d, set } = live()
    const { result, rerender } = await renderHook(() => useVoiceConversation(config, d))
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })

    set('working', 'Jeg har kigget på containeren i nat. Og der er')
    await act(async () => { rerender({}) })

    await waitFor(() => expect(api.synthesizeTtsToFile).toHaveBeenCalled())
    expect(api.synthesizeTtsToFile.mock.calls[0][1]).toBe('Jeg har kigget på containeren i nat.')
  })

  it('siger ikke den samme sætning igen når resten kommer', async () => {
    slowRecorder(0)
    const api = jest.requireMock('./voiceApi') as { synthesizeTtsToFile: jest.Mock }
    const { d, set } = live()
    const { result, rerender } = await renderHook(() => useVoiceConversation(config, d))
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })

    set('working', 'Første hele sætning står her nu. Anden')
    await act(async () => { rerender({}) })
    set('working', 'Første hele sætning står her nu. Anden hele sætning er også klar nu.')
    await act(async () => { rerender({}) })
    set('done', '')
    await act(async () => { rerender({}) })

    await waitFor(() => expect(api.synthesizeTtsToFile.mock.calls.length).toBeGreaterThanOrEqual(2))
    const spoken = api.synthesizeTtsToFile.mock.calls.map((c: unknown[]) => c[1] as string)
    expect(spoken[0]).toBe('Første hele sætning står her nu.')
    expect(spoken[1]).toBe('Anden hele sætning er også klar nu.')
    expect(spoken.join(' ')).not.toMatch(/Første hele sætning står her nu\..*Første hele/)
  })
})

describe('hænderfri holder samtalen i gang', () => {
  // Samtalen skal begynde af sig selv: et tryk på lydbølge-ikonet åbner
  // overlayet, og mikrofonen skal tændes uden at man først trykker på kuglen.
  // Fejlen var at enter() kun satte active — man stod i et overlay der ventede
  // på et tryk man ikke vidste man skulle give.
  it('enter starter lytningen af sig selv — uden at nogen trykker', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { result.current.enter() })

    await waitFor(() => expect(rec.record).toHaveBeenCalledTimes(1))
    // `record` kan kaldes i samme mikrotask som `setState('listening')` endnu
    // ikke er committet — derfor ventes der paa tilstanden selv. Uden dette
    // laeste testen 'idle' cirka hver tredje koersel (maalt 27/10-2026).
    await waitFor(() => expect(result.current.state).toBe('listening'))
  })

  it('lytter automatisk videre under et værktøj og sender næste spørgsmål uden nyt job', async () => {
    const mic = slowRecorder(0)
    Object.assign(mic, { getStatus: () => ({isRecording:true,metering:-68}) })
    const sendMessage = jest.fn().mockResolvedValue({runId:'own'})
    const followup = jest.fn().mockResolvedValue('En anden ting.')
    const data = {...deps,sendMessage, followup, toolBusy:false, runId:'own'}
    const {result,rerender} = await renderHook(()=>useVoiceConversation(config,data))
    await act(async()=>result.current.enter())
    await waitFor(()=>expect(result.current.state).toBe('listening'))
    await act(async()=>result.current.stopListening())
    data.status='working'
    data.toolBusy=true
    await rerender({})
    await waitFor(()=>expect(mic.record).toHaveBeenCalledTimes(2))
    await act(async()=>result.current.stopListening())
    expect(sendMessage).toHaveBeenCalledTimes(1)
    expect(followup).toHaveBeenCalledWith('hej Jarvis','own',expect.anything())
    const api = jest.requireMock('./voiceApi')
    await waitFor(()=>expect(api.synthesizeTtsToFile).toHaveBeenCalledWith(config,'En anden ting.',expect.anything()))
    await act(async()=>result.current.exit())
    sendMessage.mock.calls[0][2]('For sent')
    expect(api.synthesizeTtsToFile).toHaveBeenCalledTimes(1)
  })

  it('tænder ikke mikrofonen hvis samtalen lukkes før den er oppe', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => {
      result.current.enter()
      result.current.exit()          // lukket med det samme
    })

    await new Promise((r) => setTimeout(r, 500))
    expect(rec.record).not.toHaveBeenCalled()
  })

  // En pause hvor man tænker må ikke afslutte samtalen. Men mikrofonen må
  // heller ikke stå åben i stuen resten af dagen, så der er en grænse.
  it('lytter igen efter én tom runde — og holder så inde', async () => {
    const rec = slowRecorder(0)
    const api = jest.requireMock('./voiceApi') as { transcribeAudio: jest.Mock }
    const { result } = await renderHook(() => useVoiceConversation(config, deps))

    // enter() er nu selv den første optagelse — der skal ikke trykkes.
    api.transcribeAudio.mockResolvedValue({ status: 'ok', text: '' })
    await act(async () => { result.current.enter() })
    await waitFor(() => expect(rec.record).toHaveBeenCalledTimes(1))

    // Tom runde 1: den lytter igen af sig selv.
    await act(async () => { await result.current.stopListening() })
    await waitFor(() => expect(rec.record).toHaveBeenCalledTimes(2))

    // Tom runde 2: nu holder den inde i stedet for at blive ved.
    await act(async () => { await result.current.stopListening() })
    await new Promise((r) => setTimeout(r, 600))
    expect(rec.record).toHaveBeenCalledTimes(2)
    expect(result.current.problem).toMatch(/hørte ikke noget/)
  })
})

describe('hænderfri stopper af sig selv', () => {
  /** Optager hvis niveau kan styres udefra — sådan som getStatus() leverer det. */
  function meteredRecorder() {
    const rec: {
      uri: string; prepareToRecordAsync: jest.Mock; record: jest.Mock
      stop: jest.Mock; db: number; getStatus: () => { isRecording: boolean; metering: number; url: null }
    } = {
      uri: 'file:///cache/utterance.m4a',
      prepareToRecordAsync: jest.fn(async () => undefined),
      record: jest.fn(),
      stop: jest.fn(async () => undefined),
      db: -160,
      getStatus: () => ({ isRecording: true, metering: rec.db, url: null }),
    }
    // Hook'en laver TO optagere: én til det du siger («voice_recognition») og
    // én der lytter efter om du taler hen over ham («voice_communication»).
    // De skelnes på deres KILDE og ikke på kaldrækkefølgen — rækkefølgen
    // holder ikke, fordi komponenten rendres flere gange.
    const monitorRec = { ...rec, stop: jest.fn(async () => undefined) }
    ;(audio.useAudioRecorder as jest.Mock).mockImplementation((opts) =>
      opts?.android?.audioSource === 'voice_communication' ? monitorRec : rec)
    return rec
  }

  // Dette er fejlen «samtale mode reagerer han ikke»: stilheds-grænsen lå i
  // optagerens status-tilbagekald, som ikke bærer metering og først fyrer når
  // optagelsen SLUTTER. Den blev derfor aldrig nået, og mikrofonen stod åben.
  it('sender ytringen når du holder pause — uden at nogen trykker', async () => {
    const rec = meteredRecorder()
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })
    expect(rec.record).toHaveBeenCalled()

    rec.db = -15                                   // du taler
    await act(async () => { await new Promise((r) => setTimeout(r, 400)) })
    expect(rec.stop).not.toHaveBeenCalled()

    rec.db = -70                                   // du holder pause
    await act(async () => { await new Promise((r) => setTimeout(r, 1800)) })

    await waitFor(() => expect(rec.stop).toHaveBeenCalled())
    expect(deps.sendMessage).toHaveBeenCalledWith('hej Jarvis')
  })

  it('sender ikke noget afsted når der aldrig blev talt', async () => {
    const rec = meteredRecorder()
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })

    rec.db = -80
    await act(async () => { await new Promise((r) => setTimeout(r, 2000)) })
    expect(rec.stop).not.toHaveBeenCalled()
    await act(async () => { await result.current.exit() })
  })
})

describe('luk samtalen uden at sende', () => {
  it('kasserer den åbne mikrofon og uploader ikke en halv sætning', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { result.current.enter(); await result.current.startListening() })
    await act(async () => { result.current.exit() })
    expect(rec.stop).toHaveBeenCalledTimes(1)
    expect(jest.requireMock('./voiceApi').transcribeAudio).not.toHaveBeenCalled()
    expect(deps.sendMessage).not.toHaveBeenCalled()
    expect(result.current.active).toBe(false)
  })

  it('starter ikke efter en afbrudt mikrofontilladelse', async () => {
    const rec = slowRecorder(0)
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => {
      const first = result.current.startListening()
      const second = result.current.startListening()
      result.current.exit()
      await Promise.all([first, second])
    })
    expect(audio.requestRecordingPermissionsAsync).toHaveBeenCalledTimes(1)
    expect(rec.record).not.toHaveBeenCalled()
  })

  it('sender ikke tekst, der ankommer efter lukning', async () => {
    slowRecorder(0)
    const api = jest.requireMock('./voiceApi')
    let finish!: (value: {status:string; text:string}) => void
    api.transcribeAudio.mockImplementationOnce(() => new Promise(resolve => {finish = resolve}))
    const { result } = await renderHook(() => useVoiceConversation(config, deps))
    await act(async () => { await result.current.startListening() })
    let stop!: Promise<void>
    await act(async () => { stop = result.current.stopListening() })
    await act(async () => {
      result.current.exit()
      finish({status:'ok', text:'forsinket'})
      await stop
    })
    expect(deps.sendMessage).not.toHaveBeenCalled()
    expect(result.current.state).toBe('idle')
  })
})

it('kasserer en mislykket Android-optagelse selv om native stadig har en uri', async () => {
  const rec = slowRecorder(0)
  ;(rec.stop as jest.Mock).mockResolvedValueOnce({ isRecording: false, durationMillis: 0 })
  const { result } = await renderHook(() => useVoiceConversation(config, deps))
  await act(async () => { await result.current.startListening() })
  await act(async () => { await result.current.stopListening() })
  expect(result.current.problem).toMatch(/optagelse/)
  expect(jest.requireMock('./voiceApi').transcribeAudio).not.toHaveBeenCalled()
  expect(jest.requireMock('expo-file-system/legacy').deleteAsync).toHaveBeenCalledWith(rec.uri, {idempotent:true})
})

it('lukker ved skift fra chat til kode uden at sende lyd i den nye samtale', async () => {
  const rec = slowRecorder(0)
  let scope = 'chat'
  const { result, rerender } = await renderHook(() => useVoiceConversation(config, {...deps, scope}))
  await act(async () => { result.current.enter(); await result.current.startListening() })
  scope = 'code'
  await rerender({})
  expect(rec.stop).toHaveBeenCalledTimes(1)
  expect(result.current.active).toBe(false)
  expect(jest.requireMock('./voiceApi').transcribeAudio).not.toHaveBeenCalled()
})

it('genåbner ikke mikrofonen før den tidligere optager er helt frigivet', async () => {
  const rec = slowRecorder(0)
  let release!: () => void
  ;(rec.stop as jest.Mock).mockImplementationOnce(() => new Promise<void>(resolve => { release = resolve }))
  const { result } = await renderHook(() => useVoiceConversation(config, deps))
  await act(async () => { await result.current.startListening() })
  let restart!: Promise<void>
  await act(async () => {
    result.current.exit()
    restart = result.current.startListening()
  })
  expect(rec.prepareToRecordAsync).toHaveBeenCalledTimes(1)
  await act(async () => { release(); await restart })
  expect(rec.record).toHaveBeenCalledTimes(2)
})

it('viser valgt transskription og afslutter en ventetid uden stream', async () => {
  const rec = slowRecorder(0)
  rec.prepareToRecordAsync.mockResolvedValue(undefined)
  jest.requireMock('./voiceApi').transcribeAudio.mockResolvedValueOnce({status:'ok',text:'hej',provider:'openai'})
  const { result } = await renderHook(() => useVoiceConversation(config, deps))
  jest.useFakeTimers()
  try {
    await act(async () => { await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })
    expect(result.current.lastTranscriber).toBe('openai')
    await act(async () => { jest.advanceTimersByTime(16000) })
    expect(result.current.state).toBe('idle')
    expect(result.current.problem).toMatch(/ikke startet/)
    expect(deps.sendMessage).toHaveBeenCalledTimes(1)
  } finally { jest.useRealTimers() }
})

it('lukker efter 30 sekunders stilhed uden at sende lyd eller tænde igen', async () => {
  const recorder = {
    uri:'file:///cache/stille.m4a', record:jest.fn(),
    prepareToRecordAsync:jest.fn(), stop:jest.fn(async () => undefined),
    getStatus: () => ({isRecording:true, metering:-70}),
  }
  ;(audio.useAudioRecorder as jest.Mock).mockReturnValue(recorder)
  const { result } = await renderHook(() => useVoiceConversation(config, deps))
  jest.useFakeTimers()
  try {
    await act(async () => { result.current.enter(); await result.current.startListening() })
    await act(async () => { jest.advanceTimersByTime(31000) })
    expect(result.current.state).toBe('idle')
    expect(result.current.problem).toMatch(/hørte ikke noget/)
    expect(recorder.stop).toHaveBeenCalledTimes(1)
    expect(recorder.record).toHaveBeenCalledTimes(1)
    expect(jest.requireMock('./voiceApi').transcribeAudio).not.toHaveBeenCalled()
  } finally { jest.useRealTimers() }
})

describe('afbrydelse under afspilning', () => {
  const original = NativeModules.VoiceClip
  const trim = jest.fn()
  beforeEach(() => {
    jest.useFakeTimers()
    trim.mockResolvedValue('file:///cache/clip.m4a')
    NativeModules.VoiceClip = { trim }
  })
  afterEach(() => {
    NativeModules.VoiceClip = original
    jest.useRealTimers()
  })

  async function speaking() {
    const makeRecorder = (name:string) => ({
      uri:'file:///cache/' + name + '.m4a',
      prepareToRecordAsync:jest.fn(), record:jest.fn(), stop:jest.fn(async () => undefined),
      db:-65,
      getStatus() { return { isRecording:true, metering:this.db } },
    })
    const mic = makeRecorder('mic')
    const monitor = makeRecorder('monitor')
    ;(audio.useAudioRecorder as jest.Mock).mockImplementation(opts =>
      opts?.android?.audioSource === 'voice_communication' ? monitor : mic)
    const player = { addListener:jest.fn(), play:jest.fn(), pause:jest.fn(), remove:jest.fn(),
      release:jest.fn(), volume:1 }
    ;(audio.createAudioPlayer as jest.Mock).mockReturnValueOnce(player)
    const sendMessage = jest.fn().mockResolvedValueOnce({runId:'a'}).mockResolvedValue({runId:'b'})
    const api = jest.requireMock('./voiceApi')
    const live = {
      status:'idle', runId:null as string|null, completed:null as {runId:string; text:string}|null,
      text:'', blocks:[], sendMessage, extractText:() => live.text,
    }
    const {result,rerender} = await renderHook(() => useVoiceConversation(config, live))
    await act(async () => { result.current.enter(); await result.current.startListening() })
    await act(async () => { await result.current.stopListening() })
    live.runId = 'a'
    live.status = 'working'
    live.text = 'Her er en god forklaring på det første spørgsmål.'
    await rerender({})
    expect(result.current.state).toBe('speaking')
    expect(monitor.record).toHaveBeenCalledTimes(1)
    const samples = async (count: number, db: number) => {
      monitor.db = db
      await act(async () => { jest.advanceTimersByTime(count * 60) })
    }
    await samples(12, -65)
    await samples(2, -30)
    expect(player.volume).toBeCloseTo(0.1)
    return { result, rerender, live, mic, monitor, player, samples, sendMessage, api }
  }

  it('fortsætter på præcis samme mikrofon og sender kun det beskårne klip', async () => {
    const {result, mic, monitor, samples, player, sendMessage, api, live, rerender} = await speaking()
    await samples(3, -31)
    expect(result.current.state).toBe('listening')
    expect(player.release).toHaveBeenCalledTimes(1)
    expect(mic.record).toHaveBeenCalledTimes(1)
    expect(monitor.stop).not.toHaveBeenCalled()
    api.transcribeAudio.mockResolvedValueOnce({status:'ok',text:'Vent lige et øjeblik'})
    await samples(22, -68)
    expect(monitor.stop).toHaveBeenCalledTimes(1)
    expect(trim).toHaveBeenCalledWith(monitor.uri, 600)
    expect(api.transcribeAudio.mock.calls[1][1]).toBe('file:///cache/clip.m4a')
    expect(sendMessage.mock.calls[1][0]).toBe('Vent lige et øjeblik')
    expect(api.synthesizeTtsToFile).toHaveBeenCalledTimes(1)
    live.status = 'done'
    live.completed = {runId:'a',text:'En forsinket slutning fra den gamle tur.'}
    await rerender({})
    expect(api.synthesizeTtsToFile).toHaveBeenCalledTimes(1)
    live.completed = {runId:'b',text:'Jeg venter.'}
    await rerender({})
    expect(api.synthesizeTtsToFile.mock.calls[1][1]).toContain('Jeg venter')
    await act(async () => { result.current.exit() })
  })

  it('gendanner lydstyrken efter ekko uden at uploade, sende eller afbryde', async () => {
    const {result, samples, player, sendMessage, api} = await speaking()
    await samples(3, -54)
    expect(player.volume).toBe(1)
    expect(result.current.state).toBe('speaking')
    expect(player.release).not.toHaveBeenCalled()
    await act(async () => { result.current.exit() })
    expect(trim).not.toHaveBeenCalled()
    expect(api.transcribeAudio).toHaveBeenCalledTimes(1)
    expect(sendMessage).toHaveBeenCalledTimes(1)
  })

  it('sender aldrig hele monitorfilen hvis beskæringen fejler', async () => {
    const {result, samples, api} = await speaking()
    trim.mockRejectedValueOnce(new Error('decoder'))
    await samples(3, -30)
    await samples(22, -68)
    expect(api.transcribeAudio).toHaveBeenCalledTimes(1)
    expect(result.current.problem).toMatch(/isolere/)
    await act(async () => { result.current.exit() })
  })

  it('kasserer resultatet hvis samtalen lukkes under beskæring', async () => {
    const {result, samples, api} = await speaking()
    let finish!: (uri:string) => void
    trim.mockImplementationOnce(() => new Promise(resolve => {finish = resolve}))
    await samples(3, -32)
    await samples(22, -68)
    await act(async () => {
      result.current.exit()
      finish('file:///cache/sent.m4a')
    })
    expect(jest.requireMock('expo-file-system/legacy').deleteAsync).toHaveBeenCalledWith('file:///cache/sent.m4a', {idempotent:true})
    expect(api.transcribeAudio).toHaveBeenCalledTimes(1)
  })

  it('lægger nye ord i en kladde når den gamle tur stadig arbejder', async () => {
    const {result, samples, sendMessage, api} = await speaking()
    sendMessage.mockResolvedValueOnce({draft:true,reason:'Stadig i gang'})
    await samples(3, -31)
    await samples(22, -68)
    expect(result.current.active).toBe(false)
    expect(api.synthesizeTtsToFile).toHaveBeenCalledTimes(1)
  })
})
