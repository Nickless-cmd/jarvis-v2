import {
  logFlade,
  nulstilFladeLog,
  opretFladeLogSender,
  saetFladeLogSender,
  type FladeObservation,
  type FladeSnapshot,
} from './fladeLog'

const observation: FladeObservation = {
  udfald: 'native',
  foer: '{}',
  efter: '{}',
  blok: '{}',
  className: 'language-jarvis-ui',
  lang: 'jarvis-ui',
  kode: '{}',
}

afterEach(() => nulstilFladeLog())

describe('mobilens flade-log', () => {
  it('sender ikke renderindhold til telemetri', () => {
    const sendt: FladeSnapshot[] = []
    opretFladeLogSender(() => null, (snapshot) => sendt.push(snapshot))(observation)
    expect(sendt[0]).toMatchObject({ foer: '', efter: '', blok: '', className: '', lang: '', kode: '' })
  })

  it('sætter den aktuelle run_id på hvert snapshot ved sendetid', () => {
    let runId: string | null = 'visible-mobile-1'
    const sendt: FladeSnapshot[] = []
    const send = opretFladeLogSender(() => runId, (snapshot) => sendt.push(snapshot))

    send(observation)
    runId = 'visible-mobile-2'
    send({ ...observation, blok: 'anden blok' })

    expect(sendt.map((snapshot) => snapshot.run_id)).toEqual([
      'visible-mobile-1',
      'visible-mobile-2',
    ])
    expect(sendt.every((snapshot) => snapshot.besked_id === '')).toBe(true)
  })

  it('sender en reel renderobservation gennem den konfigurerede sender', () => {
    const sendt: FladeObservation[] = []
    saetFladeLogSender((snapshot) => sendt.push(snapshot))

    logFlade(observation)

    expect(sendt).toEqual([observation])
  })

  it('holder payloaden inden for serverens route-kontrakt', () => {
    const sendt: FladeObservation[] = []
    saetFladeLogSender((snapshot) => sendt.push(snapshot))

    logFlade({
      ...observation,
      foer: 'f'.repeat(2_001),
      efter: 'e'.repeat(2_001),
      blok: 'b'.repeat(8_001),
      className: 'c'.repeat(301),
      lang: 'l'.repeat(101),
      kode: 'k'.repeat(4_001),
    })

    expect(sendt[0]).toMatchObject({
      foer: 'f'.repeat(2_000),
      efter: 'e'.repeat(2_000),
      blok: 'b'.repeat(8_000),
      className: 'c'.repeat(300),
      lang: 'l'.repeat(100),
      kode: 'k'.repeat(4_000),
    })
  })
})
