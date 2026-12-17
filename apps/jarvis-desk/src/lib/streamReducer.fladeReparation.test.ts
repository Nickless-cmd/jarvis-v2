import { afterEach, describe, expect, it, vi } from 'vitest'
import { createElement } from 'react'
import { render, screen, cleanup } from '@testing-library/react'
import { getSession } from './api'
import { foldToolResults } from './foldToolResults'
import { BlocksRenderer } from '../components/rich/BlocksRenderer'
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

  it('slår blokken op på dens identitet, også når den har en anden plads', () => {
    // Samme strøm, men hver blok ligger tre pladser længere fremme.
    const flyttet = indhold.map((f) => ('index' in f ? { ...f, index: f.index + 3 } : f))
    expect(tekster(spil(rettelser, spil(flyttet)))).toEqual(gemt)
  })

  it('blokidentiteten overlever genindlæsning: en rettelse finder den gemte blok på dens id', () => {
    const live = spil(indhold)
    const foer = new Map(live.blocks.flatMap((b) => (b?.type === 'text' && b.blokId ? [[b.blokId, b.text] as const] : [])))
    // Den gemte tur (fixturen) med den uretttede tekst, som den så ud da serveren gemte den.
    const persisteret = fixture.gemt.map((b) => (b.type === 'text' ? { ...b, text: foer.get(String(b.blok_id)) } : b))
    const genindlaest = { ...live, blocks: foldToolResults(persisteret as Array<Record<string, unknown>>) }
    const ids = genindlaest.blocks.flatMap((b) => (b?.type === 'text' ? [b.blokId] : []))
    expect(ids).toEqual(fixture.gemt.flatMap((b) => (b.type === 'text' ? [b.blok_id] : [])))
    expect(ids.every(Boolean)).toBe(true)
    expect(tekster(spil(rettelser, genindlaest))).toEqual(gemt)
  })

  it('en ukendt blokidentitet retter intet', () => {
    const s = spil(indhold)
    for (const r of rettelser) {
      if (r.type !== 'system_event') throw new Error('forventede system_event')
      const fremmed = { ...r, payload: { ...(r.payload as object), block_id: 'blk_ukendt' } }
      expect(streamReducer(s, fremmed)).toBe(s)
    }
  })
})

describe('genindlæsning gennem historik-hydreringen', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals() })

  const hydrer = async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ session: {
      id: 's-fler',
      messages: [{ id: 'm1', role: 'assistant', content: fixture.indhold, content_json: fixture.gemt, created_at: '2026-12-16T00:00:00Z' }],
    } }), { status: 200, headers: { 'content-type': 'application/json' } })))
    const svar = await getSession({ apiBaseUrl: 'http://test', authToken: 't' }, 's-fler')
    return svar!.messages[0]!.content
  }

  it('viser samme tekster som live og beholder hver flades identitet på sin blok', async () => {
    const hydreret = await hydrer()
    const live = liveBlokke(spil(frames))
    const tekstblokke = (blokke: typeof live) => blokke.flatMap((b) => (b.type === 'text' ? [b] : []))
    expect(tekstblokke(hydreret).map((b) => b.text.trim())).toEqual(tekstblokke(live).map((b) => b.text.trim()))
    expect(tekstblokke(hydreret).map((b) => b.fladeBindinger?.map((f) => `${f.surfaceId}:${f.revision}`)))
      .toEqual(tekstblokke(live).map((b) => b.rettedeFlader?.map((f) => f.noegle)))
  })

  it('tegner alle fire reparerede flader', async () => {
    render(createElement(BlocksRenderer, { blocks: await hydrer(), density: 'full', streaming: false }))
    for (const titel of ['A', 'B', 'C', 'D']) expect(await screen.findByText(titel)).toBeTruthy()
    expect(screen.queryByText(/en flade kunne ikke vises/)).toBeNull()
  })
})
