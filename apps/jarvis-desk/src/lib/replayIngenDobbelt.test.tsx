/**
 * Scenarie 35 — klientens replay-vej tegner ikke fladen to gange.
 *
 * Et reconnect/relay-replay sender hele run'ets frames igen (fra message_start).
 * Reduceren skal ende med de samme blokke og præcis én afslutning, som hvis
 * framene kun var set én gang.
 */
import { readFileSync } from 'node:fs'
import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { BlocksRenderer } from '../components/rich/BlocksRenderer'
import { streamReducer, initialStreamState, liveBlokke } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const { frames } = JSON.parse(readFileSync('src/lib/__fixtures__/streamFrames.json', 'utf-8')) as { frames: string[] }
const events = frames.map((f) => JSON.parse(f.slice(f.indexOf('data: ') + 6)) as StreamEvent)
const kør = (evs: StreamEvent[]) => evs.reduce(streamReducer, initialStreamState())
// `startet` (vægur) og `blokId` (løbenummer) er stempler, ikke indhold — de må
// gerne afvige; antal, rækkefølge, id, runde og tekst må ikke.
const synlige = (evs: StreamEvent[]) =>
  liveBlokke(kør(evs))
    .filter((b) => b.type !== 'tool_use_summary')
    .map((b) => {
      const { startet, blokId, ...rest } = b as Record<string, unknown>
      void startet; void blokId
      return rest
    })

describe('klientens replay-vej: ingen dobbelt flade', () => {
  it('fixturen har præcis én message_start og én message_stop', () => {
    expect(events.filter((e) => e.type === 'message_start')).toHaveLength(1)
    expect(events.filter((e) => e.type === 'message_stop')).toHaveLength(1)
  })

  it('hele run-streamen spillet to gange giver de samme blokke som én gang', () => {
    const én = synlige(events)
    expect(én.length).toBeGreaterThan(0)
    expect(synlige([...events, ...events])).toEqual(én)
  })

  it('replay midt i en kørende tur (reconnect) giver de samme blokke', () => {
    const midt = Math.max(2, Math.floor(events.length / 2))
    const én = synlige(events)
    expect(synlige([...events.slice(0, midt), ...events])).toEqual(én)
  })

  it('tool_use-id og tekst forekommer ikke to gange efter replay', () => {
    const b = synlige([...events, ...events])
    const ider = b.filter((x) => x.type === 'tool_use').map((x) => x.id as string)
    expect(new Set(ider).size).toBe(ider.length)
    const tekster = b.filter((x) => x.type === 'text').map((x) => x.text as string)
    expect(new Set(tekster).size).toBe(tekster.length)
  })

  it('status ender done efter replay', () => {
    expect(kør([...events, ...events]).status).toBe('done')
  })

  it('den tegnede flade indeholder hver tekst præcis én gang efter replay', () => {
    const blokke = liveBlokke(kør([...events, ...events]))
    const { container } = render(<BlocksRenderer blocks={blokke} density="full" streaming={false} />)
    const t = container.textContent ?? ''
    for (const tekst of ['Jeg tjekker filen.', 'Der ligger én fil.']) {
      expect(t.split(tekst).length - 1).toBe(1)
    }
  })
})
