import { describe, expect, it } from 'vitest'
import { opretFladeLogSender, type FladeObservation, type FladeSnapshot } from './fladeLog'

const observation: FladeObservation = {
  udfald: 'native',
  foer: 'før',
  efter: 'efter',
  blok: '```jarvis-ui\n{}\n```',
  className: 'language-jarvis-ui',
  lang: 'jarvis-ui',
  kode: '{}',
}

describe('opretFladeLogSender', () => {
  it('sender ikke renderindhold til telemetri', () => {
    const sendt: FladeSnapshot[] = []
    opretFladeLogSender(() => null, (snapshot) => sendt.push(snapshot))(observation)
    expect(sendt[0]).toMatchObject({ foer: '', efter: '', blok: '', className: '', lang: '', kode: '' })
  })

  it('sætter den aktuelle run_id på hvert snapshot ved sendetid', () => {
    let runId: string | null = 'visible-desk-1'
    const sendt: FladeSnapshot[] = []
    const send = opretFladeLogSender(() => runId, (snapshot) => sendt.push(snapshot))

    send(observation)
    runId = 'visible-desk-2'
    send({ ...observation, blok: 'anden blok' })

    expect(sendt.map((snapshot) => snapshot.run_id)).toEqual([
      'visible-desk-1',
      'visible-desk-2',
    ])
    expect(sendt.every((snapshot) => snapshot.besked_id === '')).toBe(true)
  })
})
