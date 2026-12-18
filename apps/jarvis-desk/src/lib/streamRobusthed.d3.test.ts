/**
 * Acceptkrav 19, 32, 33 og 34 (klientsiden) — ægte SSE-parser (`startStream`)
 * og ægte reducer, men med BYTE-fragmenteret transport.
 *
 * - 19: framegrænser, `event:`/`data:`-linjer og fence-markører (```jarvis-ui)
 *   skåret ved vilkårlige byte-positioner (også midt i en UTF-8-kodepunkt)
 *   giver samme events og samme reducer-tilstand som den usplittede strøm.
 * - 33: den afleverede prosa er BYTE-FOR-BYTE den streamede tekst.
 * - 32: senere syntese giver ingen anden svargrænse: ét message_stop, en
 *   dublet-terminal ændrer intet.
 * - 34: afbrudt strøm uden terminal ender aldrig som 'done'; terminalen
 *   tæller præcis én gang uanset hvor forbindelsen blev skåret.
 */
import { describe, it, expect, vi } from 'vitest'
import { startStream } from './streamClient'
import { streamReducer, initialStreamState, liveBlokke } from './streamReducer'
import type { StreamEvent } from './sseProtocol'
import type { StreamState } from './streamReducer'

const frame = (type: string, body: Record<string, unknown>) =>
  `event: ${type}\ndata: ${JSON.stringify({ type, ...body })}\n\n`
const sys = (kind: string, payload: Record<string, unknown>) => frame('system_event', { kind, payload })
const delta = (index: number, text: string) =>
  frame('content_block_delta', { index, delta: { type: 'text_delta', text } })

/** Prosa med markører skåret midt i delta'erne, multibyte tegn, og haler. */
const DELTAS = [
  'Her er tallene.\n',
  '``',
  '`jarvis-ui\n{"type":"tab',
  'le","title":"æøå 🙂 日本"}\n``',
  '`\n',
  'Færdig — ✓  \n\n',
]
const SYNTESE = ['Syntese: ', 'ét svar.', '\n']

function strøm(medDobbeltTerminal = false): string[] {
  const f = [
    sys('run', { run_id: 'r1' }),
    frame('message_start', { message: { id: 'r1', type: 'message', role: 'assistant', model: 'm', content: [], stop_reason: null, usage: { input_tokens: 1, output_tokens: 0 } } }),
    sys('round_start', { run_id: 'r1', round_key: 'r1:round:0', round_index: 0 }),
    frame('content_block_start', { index: 0, content_block: { type: 'text', text: '', round_key: 'r1:round:0' } }),
    ...DELTAS.map((d) => delta(0, d)),
    frame('content_block_stop', { index: 0 }),
    frame('content_block_start', { index: 1, content_block: { type: 'tool_use', id: 't1', name: 'bash', input: {}, round_key: 'r1:round:0' } }),
    frame('content_block_delta', { index: 1, delta: { type: 'input_json_delta', partial_json: '{"command":"ls"}' } }),
    frame('content_block_stop', { index: 1 }),
    frame('content_block_start', { index: 2, content_block: { type: 'tool_result', tool_use_id: 't1', status: 'ok', content: 'fil.txt', is_error: false } }),
    frame('content_block_stop', { index: 2 }),
    sys('round_complete', { run_id: 'r1', round_id: 't1', tool_use_ids: ['t1'] }),
    sys('round_start', { run_id: 'r1', round_key: 'r1:round:1', round_index: 1 }),
    frame('content_block_start', { index: 3, content_block: { type: 'text', text: '', round_key: 'r1:round:1' } }),
    ...SYNTESE.map((d) => delta(3, d)),
    frame('content_block_stop', { index: 3 }),
    frame('message_delta', { delta: { stop_reason: 'end_turn' }, usage: { output_tokens: 1 } }),
    frame('message_stop', {}),
  ]
  if (medDobbeltTerminal) f.push(frame('message_stop', {}))
  return f
}

const enc = new TextEncoder()
const dec = new TextDecoder()

function bytesResponse(chunks: Uint8Array[]): Response {
  const body = new ReadableStream({
    start(c) { for (const ch of chunks) c.enqueue(ch); c.close() },
  })
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } })
}

function skær(bytes: Uint8Array, snit: number[]): Uint8Array[] {
  const ud: Uint8Array[] = []
  let fra = 0
  for (const s of [...new Set(snit)].sort((a, b) => a - b)) {
    if (s <= fra || s >= bytes.length) continue
    ud.push(bytes.slice(fra, s)); fra = s
  }
  ud.push(bytes.slice(fra))
  return ud
}

function mulberry(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

async function gennem(chunks: Uint8Array[]): Promise<{ events: StreamEvent[]; fuldført: number }> {
  const events: StreamEvent[] = []
  let fuldført = 0
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(bytesResponse(chunks)))
  await new Promise<void>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('streamen afsluttede ikke')), 5000)
    startStream(
      { apiBaseUrl: 'http://test', authToken: null, sessionId: 's', message: 'hej' },
      {
        onEvent: (e) => events.push(e),
        onRunId: () => {},
        onComplete: () => { fuldført++; clearTimeout(t); resolve() },
        onError: (err) => { clearTimeout(t); reject(err instanceof Error ? err : new Error(String(err))) },
      },
    )
  })
  return { events, fuldført }
}

const reducér = (events: StreamEvent[]) =>
  events.reduce<StreamState>(streamReducer, initialStreamState())

const tekster = (s: StreamState) =>
  liveBlokke(s).filter((b) => b.type === 'text').map((b) => (b as { text: string }).text)

const FORVENTET = [DELTAS.join(''), SYNTESE.join('')]
const ALLE = enc.encode(strøm().join(''))

describe('klient-SSE under byte-fragmentering (19)', () => {
  it('referencen: usplittet strøm giver den forventede prosa', async () => {
    const { events } = await gennem([ALLE])
    expect(tekster(reducér(events))).toEqual(FORVENTET)
  })

  it('1 byte ad gangen (også midt i æøå/🙂/日本 og i ```-markøren) er identisk', async () => {
    const reference = await gennem([ALLE])
    const hver = await gennem(skær(ALLE, Array.from({ length: ALLE.length }, (_, i) => i)))
    expect(hver.events).toEqual(reference.events)
    expect(tekster(reducér(hver.events))).toEqual(FORVENTET)
  })

  it('alle to-delte snit i fence-markørens område er identiske med usplittet', async () => {
    const reference = (await gennem([ALLE])).events
    const tekst = dec.decode(ALLE)
    const fra = enc.encode(tekst.slice(0, tekst.indexOf('```jarvis-ui') - 80)).length
    const til = enc.encode(tekst.slice(0, tekst.indexOf('Færdig'))).length + 40
    for (let i = fra; i < til; i++) {
      const { events } = await gennem(skær(ALLE, [i]))
      expect(events).toEqual(reference)
    }
  })

  it('100 seedede tilfældige fragmenteringer er identiske med usplittet', async () => {
    const reference = (await gennem([ALLE])).events
    for (let seed = 1; seed <= 100; seed++) {
      const rnd = mulberry(seed)
      const n = 1 + Math.floor(rnd() * 40)
      const snit = Array.from({ length: n }, () => Math.floor(rnd() * ALLE.length))
      const { events } = await gennem(skær(ALLE, snit))
      expect(events, `seed ${seed}`).toEqual(reference)
    }
  })
})

describe('final prosa byte-for-byte (33)', () => {
  it('den afleverede tekst har samme bytes som de streamede deltas — også fragmenteret', async () => {
    const streamet = DELTAS.join('') // hvad serveren sendte, delta for delta
    for (const chunks of [[ALLE], skær(ALLE, Array.from({ length: ALLE.length }, (_, i) => i))]) {
      const s = reducér((await gennem(chunks)).events)
      const første = tekster(s)[0] as string
      expect(Buffer.from(enc.encode(første)).equals(Buffer.from(enc.encode(streamet)))).toBe(true)
      // Ingen trimning af haler, ingen normalisering af whitespace eller fences.
      expect(første.endsWith('✓  \n\n')).toBe(true)
      expect(første).toContain('```jarvis-ui\n{"type":"table","title":"æøå 🙂 日本"}\n```')
      expect(tekster(s)[1]).toBe(SYNTESE.join(''))
    }
  })
})

describe('ingen anden svargrænse og terminal én gang (32, 34)', () => {
  it('senere syntese giver præcis ét message_stop og status done', async () => {
    const { events, fuldført } = await gennem([ALLE])
    expect(events.filter((e) => e.type === 'message_stop')).toHaveLength(1)
    expect(fuldført).toBe(1)
    const s = reducér(events)
    expect(s.status).toBe('done')
    expect(tekster(s)).toHaveLength(2) // første runde + syntese; ingen tredje «svar»-blok
  })

  it('en dublet-terminal ændrer hverken blokke eller status', async () => {
    const enkelt = reducér((await gennem([ALLE])).events)
    const dobbelt = reducér((await gennem([enc.encode(strøm(true).join(''))])).events)
    expect(dobbelt.status).toBe('done')
    expect(tekster(dobbelt)).toEqual(tekster(enkelt))
    expect(liveBlokke(dobbelt).map((b) => b.type)).toEqual(liveBlokke(enkelt).map((b) => b.type))
  })

  it('en strøm skåret FØR terminalen ender aldrig som done (alle afbrydelsespunkter)', async () => {
    const alle = (await gennem([ALLE])).events
    const stop = alle.findIndex((e) => e.type === 'message_stop')
    for (let k = 1; k <= stop; k++) {
      expect(reducér(alle.slice(0, k)).status, `skåret efter event ${k}`).not.toBe('done')
    }
    expect(reducér(alle.slice(0, stop + 1)).status).toBe('done')
  })

  it('terminalen tæller én gang uanset om forbindelsen afbrydes og genoptages', async () => {
    const alle = (await gennem([ALLE])).events
    const stop = alle.findIndex((e) => e.type === 'message_stop')
    for (let snit = 1; snit < stop; snit++) {
      const før = alle.slice(0, snit).reduce<StreamState>(streamReducer, initialStreamState())
      expect(før.status).not.toBe('done')
      const efter = alle.slice(snit).reduce<StreamState>(streamReducer, før)
      expect(efter.status).toBe('done')
      expect(tekster(efter)).toEqual(FORVENTET)
    }
  })
})
