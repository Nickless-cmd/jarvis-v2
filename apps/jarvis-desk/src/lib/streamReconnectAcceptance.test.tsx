/**
 * Reconnect-accept: den FAKTISKE genforbindelseskæde, ikke en manuel slice.
 *
 * `streamAcceptance.test.ts` beviser at frames fra emitteren giver den rigtige
 * blokstruktur, og at en manuelt klippet eventliste giver samme slutstruktur.
 * Det er et deterministisk integrationsbevis — men det er ikke en
 * netvaerks-accept: der bliver aldrig forbundet igen, `fetch` svarer det samme
 * hver gang, og genoptagelsen sker ved at kalde reduceren paa et slice.
 *
 * Her maales det der faktisk sker i `startStream`s egen reconnect-loop:
 *
 *   1. POST /chat/stream/v2 leverer en afbrudt strøm (forbindelsen lukker
 *      uden `message_stop`).
 *   2. Klienten genforbinder selv — GET
 *      `/chat/runs/{run_id}/subscribe?from_idx=<vandmaerke>` — og forbruger
 *      kun halen.
 *   3. Slutstrukturen er identisk med en ubrudt strøm: ingen dubletter.
 *
 * Fire ting maales:
 *   - reconnect-kæden: metode, URL, run-id og from_idx (vandmaerket).
 *   - eventidentitet: serveren sender ingen `id:`-linjer for chat-strømmen, så
 *     identiteten er from_idx-vandmaerket — ikke Last-Event-ID (maalt, ikke
 *     antaget: derfor testes det at headeren er FRAVAERENDE).
 *   - rundeidentitet: `round_start`/`round_complete` fra serverens wire-lag
 *     giver `state.runder`, og `round_key` stempler blokkene.
 *   - klientrendering: de reducerede blokke renderes gennem `BlocksRenderer`,
 *     så teksten faktisk staar i DOM'en.
 */
import { readFileSync } from 'node:fs'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { startStream } from './streamClient'
import { streamReducer, initialStreamState, liveBlokke } from './streamReducer'
import { BlocksRenderer } from '../components/rich/BlocksRenderer'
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

const RUN_ID = fixture.message_id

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

/** Normaliseret form af det klienten viser — sammenlignelig på tværs af veje. */
function normaliser(state: StreamState): string[] {
  return liveBlokke(state).map((b) => {
    if (b.type === 'text') return `text:${(b as { text: string }).text}`
    if (b.type === 'tool_use') return `tool_use:${(b as { name: string }).name}`
    return b.type
  })
}

function reduce(events: StreamEvent[]): StreamState {
  return events.reduce<StreamState>(streamReducer, initialStreamState())
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('reconnect-accept: klientens egen genforbindelse', () => {
  it('genforbinder selv til run-loggen fra vandmaerket og duplikerer intet', async () => {
    const kald: { url: string; method: string; headers: Record<string, string> }[] = []
    const foerste = fixture.frames.slice(0, fixture.afbrudspunkt)
    const hale = fixture.frames.slice(fixture.afbrudspunkt)

    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input)
      const headers = (init?.headers ?? {}) as Record<string, string>
      kald.push({ url, method: String(init?.method ?? 'GET'), headers })
      if (kald.length === 1) {
        // Foerste forbindelse: afbrudt strøm — lukker UDEN message_stop.
        return sseResponse(foerste)
      }
      // Genforbindelsen: kun halen.
      return sseResponse(hale)
    })
    vi.stubGlobal('fetch', fetchMock)

    const events: StreamEvent[] = []
    await new Promise<void>((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('streamen afsluttede ikke')), 8000)
      startStream(
        { apiBaseUrl: 'http://test', authToken: null, sessionId: 'reconnect', message: 'hej' },
        {
          onEvent: (e) => events.push(e),
          onRunId: () => {},
          onComplete: () => { clearTimeout(t); resolve() },
          onError: (err) => { clearTimeout(t); reject(err instanceof Error ? err : new Error(String(err))) },
        },
      )
    })

    // ── 1. Kæden: POST først, derefter GET på run-loggen ──────────────────
    expect(kald).toHaveLength(2)
    const [foersteKald, andetKald] = kald
    expect(foersteKald?.method).toBe('POST')
    expect(foersteKald?.url).toContain('/chat/stream/v2')
    expect(andetKald?.method).toBe('GET')
    expect(andetKald?.url).toContain(`/chat/runs/${RUN_ID}/subscribe`)
    // Vandmaerket er antallet af forbrugte frames — ikke et tidsstempel.
    expect(andetKald?.url).toContain(`from_idx=${fixture.afbrudspunkt}`)

    // ── 2. Eventidentitet: ingen SSE-id, så ingen Last-Event-ID ───────────
    // Serveren sender ikke `id:`-linjer for chat-strømmen (maalt 9/12-2026:
    // kun jarvisx_processes.py skriver `id:`). Identiteten er from_idx, og en
    // header der ikke kan udfyldes må heller ikke sendes som om den kan.
    expect(fixture.frames.some((f) => /^id:/m.test(f))).toBe(false)
    expect(andetKald?.headers['Last-Event-ID']).toBeUndefined()

    // ── 3. Slutstrukturen er den samme som en ubrudt strøm ────────────────
    const genoptaget = reduce(events)
    const hel = reduce(
      await (async () => {
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(sseResponse(fixture.frames)))
        const alle: StreamEvent[] = []
        await new Promise<void>((resolve, reject) => {
          const t = setTimeout(() => reject(new Error('ubrudt stream afsluttede ikke')), 5000)
          startStream(
            { apiBaseUrl: 'http://test', authToken: null, sessionId: 'hel', message: 'hej' },
            {
              onEvent: (e) => alle.push(e),
              onRunId: () => {},
              onComplete: () => { clearTimeout(t); resolve() },
              onError: (err) => { clearTimeout(t); reject(err as Error) },
            },
          )
        })
        return alle
      })(),
    )

    expect(normaliser(genoptaget)).toEqual(normaliser(hel))
    expect(genoptaget.status).toBe('done')
    // Én syntese, ét værktøj — ikke to af hver efter genforbindelsen.
    expect(normaliser(genoptaget).filter((x) => x.startsWith('tool_use:'))).toHaveLength(1)
    expect(normaliser(genoptaget).filter((x) => x === 'text:Jeg tjekker filen.')).toHaveLength(1)
  }, 15000)

  it('rundeidentiteten kommer fra serverens round_start og stempler blokkene', () => {
    const state = reduce(
      fixture.frames.flatMap((f) => {
        const data = f.split('\ndata: ')[1]
        return data ? [JSON.parse(data) as StreamEvent] : []
      }),
    )

    const noegler = Object.keys(state.runder ?? {})
    expect(noegler).toHaveLength(2)
    // round_key er bygget af run-id + indeks, ikke af tid eller tekst.
    for (const n of noegler) expect(n.startsWith(RUN_ID)).toBe(true)
    expect(state.aktuelRunde).toBe(noegler[1])

    // Værktøjsblokken bærer den runde den blev FØDT i.
    const kald = liveBlokke(state).find((b) => b.type === 'tool_use') as { roundKey?: string }
    expect(kald.roundKey).toBe(noegler[0])
  })

  it('renderer de reducerede blokke gennem den faktiske komponent', () => {
    const state = reduce(
      fixture.frames.flatMap((f) => {
        const data = f.split('\ndata: ')[1]
        return data ? [JSON.parse(data) as StreamEvent] : []
      }),
    )

    render(<BlocksRenderer blocks={liveBlokke(state)} density="compact" streaming={false} />)

    expect(screen.getByText('Jeg tjekker filen.')).toBeTruthy()
    expect(screen.getByText('Der ligger én fil.')).toBeTruthy()
  })
})
