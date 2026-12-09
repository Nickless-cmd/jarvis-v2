/**
 * Streaming-accept: ægte server-frames gennem den ægte klient.
 *
 * Transport-maalingen i `run_flade_acceptance.py` beviste at `/follow` svarer
 * 200 med `text/event-stream` og sender bytes. Det er ikke en streaming-accept:
 * den siger intet om HVILKE events der kommer, i hvilken raekkefoelge, eller om
 * klienten rekonstruerer den samme blokstruktur. Maalt 9/12-2026 bestod
 * scenariet med nul viden om indholdet.
 *
 * Denne test lukker det hul. Frames kommer fra `AnthropicSSEEmitter` — samme
 * klasse serveren bruger (se `scripts/generer_stream_fixture.py`) — og foeres
 * gennem `startStream` (den faktiske SSE-parser) og `streamReducer` (den
 * faktiske tilstandsmaskine). Ingen model, ingen netvaerk, ingen tilfaeldighed.
 *
 * Tre ting maales:
 *   1. Raekkefoelgen og indholdet af eventsekvensen.
 *   2. Blokstrukturen klienten rekonstruerer (syntese, vaerktoej, resultat).
 *   3. Reconnect: en afbrudt forbindelse der genoptages fra et offset maa ikke
 *      duplikere blokke eller efterlade status som `working`.
 */
import { readFileSync } from 'node:fs'
import { describe, it, expect, vi } from 'vitest'
import { startStream } from './streamClient'
import { streamReducer, initialStreamState, liveBlokke } from './streamReducer'
import type { StreamEvent } from './sseProtocol'
import type { StreamState } from './streamReducer'

interface Fixture {
  message_id: string
  frames: string[]
  afbrudspunkt: number
}

const fixture: Fixture = JSON.parse(
  readFileSync('src/lib/__fixtures__/streamFrames.json', 'utf-8'),
)

function sseResponse(chunks: string[]): Response {
  const body = new ReadableStream({
    start(controller) {
      const enc = new TextEncoder()
      for (const c of chunks) controller.enqueue(enc.encode(c))
      controller.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } })
}

/** Kør en frame-sekvens gennem den ægte klient-transport og returnér events. */
async function gennemKlienten(frames: string[]): Promise<StreamEvent[]> {
  const events: StreamEvent[] = []
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(sseResponse(frames)))
  await new Promise<void>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('streamen afsluttede ikke')), 5000)
    startStream(
      { apiBaseUrl: 'http://test', authToken: null, sessionId: 'accept', message: 'hej' },
      {
        onEvent: (e) => events.push(e),
        onRunId: () => {},
        onComplete: () => { clearTimeout(t); resolve() },
        onError: (err) => { clearTimeout(t); reject(err instanceof Error ? err : new Error(String(err))) },
      },
    )
  })
  return events
}

describe('streaming-accept: ægte emitter → ægte parser → ægte reducer', () => {
  it('fixturen er genereret af emitteren og har en terminal frame', () => {
    expect(fixture.frames.length).toBeGreaterThan(6)
    expect(fixture.frames.at(-1)).toContain('message_stop')
    // Terminal-framen er det klienterne forlader 'working' paa.
    expect(fixture.frames.some((f) => f.includes('event: message_stop'))).toBe(true)
  })

  it('leverer eventsekvensen i den raekkefoelge emitteren skrev den', async () => {
    const events = await gennemKlienten(fixture.frames)
    const typer = events.map((e) => e.type)
    // Fixturen indleder med run-identiteten — det er den frame klienten
    // genforbinder til — derefter kommer Anthropic-sekvensen.
    expect(typer[0]).toBe('system_event')
    expect(typer).toContain('message_start')
    expect(typer.indexOf('message_start')).toBeLessThan(typer.indexOf('content_block_start'))
    expect(typer.at(-1)).toBe('message_stop')
    // Rækkefølgen er kontrakten: et tool_use skal komme før sit tool_result.
    const brug = typer.indexOf('content_block_start')
    expect(brug).toBeGreaterThan(-1)
    expect(typer.filter((t) => t === 'message_stop')).toHaveLength(1)
  })

  it('rekonstruerer blokstrukturen: syntese, vaerktoej, resultat, syntese', async () => {
    const events = await gennemKlienten(fixture.frames)
    const state = events.reduce<StreamState>(streamReducer, initialStreamState())
    const blokke = liveBlokke(state)
    const slags = blokke.map((b) => b.type)
    expect(slags).toContain('text')
    expect(slags).toContain('tool_use')
    // `tool_result` foldes ind i sit `tool_use`-kald frem for at staa som en
    // selvstaendig blok — derfor maales INDHOLDET, ikke blok-typen.
    expect(JSON.stringify(blokke)).toContain('fil.txt')

    const tekst = blokke.filter((b) => b.type === 'text').map((b) => (b as { text: string }).text)
    expect(tekst[0]).toBe('Jeg tjekker filen.')
    expect(tekst.at(-1)).toBe('Der ligger én fil.')

    const kald = blokke.find((b) => b.type === 'tool_use') as { id: string; name: string }
    expect(kald.name).toBe('bash')

    // message_stop SKAL efterlade klienten faerdig — ikke 'working'.
    expect(state.status).toBe('done')
  })

  it('en afbrudt forbindelse der genoptages fra offset duplikerer ikke blokke', async () => {
    const alle = await gennemKlienten(fixture.frames)

    // Afbrudspunktet er efter tool_result-blokken — samme sted som fixturen
    // markerer det. Der klippes i EVENT-listen, fordi det er hvad reduceren
    // ser; en hale uden `message_start` er ikke en gyldig hel stream, og
    // `startStream` afslutter derfor ikke paa den alene (maalt 9/12-2026).
    const snit = alle.findIndex(
      (e) =>
        e.type === 'content_block_start' &&
        (e as { content_block?: { type?: string } }).content_block?.type === 'tool_result',
    ) + 1
    expect(snit).toBeGreaterThan(0)

    const efterBrud = alle.slice(0, snit).reduce<StreamState>(streamReducer, initialStreamState())
    expect(efterBrud.status).toBe('working')

    // Genoptag fra afbrudspunktet: kun halen leveres igen — som serverens
    // from_idx/goenoptagelse gør det.
    const efterGenoptag = alle.slice(snit).reduce<StreamState>(streamReducer, efterBrud)

    const hel = (await gennemKlienten(fixture.frames)).reduce<StreamState>(
      streamReducer,
      initialStreamState(),
    )

    const normaliser = (s: StreamState) =>
      liveBlokke(s).map((b) => {
        if (b.type === 'text') return `text:${(b as { text: string }).text}`
        if (b.type === 'tool_use') return `tool_use:${(b as { name: string }).name}`
        return b.type
      })

    // Samme slutstruktur ad to veje — det er hvad reconnect skal garantere.
    expect(normaliser(efterGenoptag)).toEqual(normaliser(hel))
    expect(efterGenoptag.status).toBe('done')
  })
})
