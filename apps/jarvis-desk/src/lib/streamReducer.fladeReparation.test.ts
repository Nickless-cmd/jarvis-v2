import { describe, expect, it } from 'vitest'
import { initialStreamState, liveBlokke, streamReducer, type StreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'
import fixture from './__fixtures__/fladeReparation.json'

// Frames fra den rigtige runtime + v2-oversætter (tests/test_flade_reparation_stream.py).
const frames = fixture.frames as unknown as StreamEvent[]
const rettelser = frames.filter((f) => f.type === 'system_event' && f.kind === 'scan_correction')
const indhold = frames.filter((f) => !rettelser.includes(f))
// Live-strømmen bærer rundeskillets blanklinjer foran teksten; den gemte tur gør ikke.
const gemt = fixture.gemt.flatMap((b) => (b.type === 'text' ? [String(b.text).trim()] : []))

const spil = (events: StreamEvent[], s: StreamState = initialStreamState()) => events.reduce(streamReducer, s)
const tekster = (s: StreamState) => liveBlokke(s).flatMap((b) => (b.type === 'text' ? [b.text.trim()] : []))

describe('fladereparation over flere flader, blokke og runder', () => {
  it('live viser det samme som den gemte tur, med skill-fladen foran', () => {
    const s = spil(frames)
    expect(tekster(s)).toEqual(gemt)
    expect(liveBlokke(s)[0]?.type).toBe('skill_surface')
    expect(fixture.gemt[0]?.type).toBe('skill_surface')
  })

  it('genspillede events ændrer intet', () => {
    const s = spil(frames)
    for (const r of rettelser) expect(streamReducer(s, r)).toBe(s)
    expect(spil([...rettelser, ...rettelser], s)).toBe(s)
  })

  it('rækkefølgen mellem rettelserne er ligegyldig', () => {
    expect(tekster(spil([...rettelser].reverse(), spil(indhold)))).toEqual(gemt)
  })

  it('en rettelse af en arbejdsblok rører ikke terminalsvaret, heller ikke ved gentagelse', () => {
    const foer = spil(indhold)
    const efter = spil([rettelser[0]!, rettelser[0]!], foer)
    expect(tekster(efter).slice(1)).toEqual(tekster(foer).slice(1))
    expect(tekster(efter)[0]).not.toBe(tekster(foer)[0])
  })

  it('reconnect fra start — efter fuld tur og midt i rettelserne — giver samme resultat', () => {
    expect(tekster(spil(frames, spil(frames)))).toEqual(gemt)
    const halv = spil([...indhold, ...rettelser.slice(0, 1)])
    expect(tekster(spil(frames, halv))).toEqual(gemt)
  })
})
