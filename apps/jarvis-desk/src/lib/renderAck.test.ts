import { describe, expect, it, vi } from 'vitest'
import { RenderAckCoordinator } from './renderAck'

describe('render ack coordinator', () => {
  it('only reports an offered exact span and consumes its nonce once', async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send)
    c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
    c.mounted(2, 5, 9)
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10)
    c.mounted(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(1)
    const [url, init] = send.mock.calls[0]!
    expect(url).toBe('http://t/chat/render-ack')
    expect(JSON.parse(init.body)).toMatchObject({ run_id:'run', session_id:'session', surface_id:'surface', outcome:'rendered' })
  })

  it('reports interactive_ready only as a follow-up after rendered', async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send)
    c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
    // Uden et forbrugt tilbud er der intet at rapportere om.
    c.interactive(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
    // Serveren accepterer kun interactive_ready EFTER rendered for samme tilbud (sendes når rendered-svaret er kommet).
    c.interactive(2, 5, 10)
    await new Promise(r => setTimeout(r, 0))
    expect(send).toHaveBeenCalledTimes(2)
    expect(JSON.parse(send.mock.calls[1]![1].body)).toMatchObject({
      run_id:'run', session_id:'session', surface_id:'surface', outcome:'interactive_ready' })
    // Tilbuddet er forbrugt — en gentagen melding må ikke sende igen.
    c.interactive(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(2)
  })

  it('rejects foreign, malformed, mixed-connection and expired offers', () => {
    let now = 0
    const send = vi.fn()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => now)
    const offer = { type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 }
    c.offer({ ...offer, session_id:'other' })
    c.offer({ ...offer, revision:true })
    c.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    c.offer(offer)
    c.offer({ ...offer, connection_id:'other', surface_id:'other' })
    now = 2000
    c.finish()                         // tilbuddet følger præsentationen; efter terminal lever det ticketens levetid (120 s)
    now = 2000 + 120_001
    c.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    c.close()
    c.offer(offer)
    c.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
  })
})

it('allows only a timely failed report after terminal, then clears the offer', () => {
  vi.useFakeTimers()
  try {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
    const offer = { type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 }
    c.offer(offer)
    vi.advanceTimersByTime(1000)
    c.finish()
    c.offer({ ...offer, surface_id:'new', block_index:3 })
    c.failed(2, 5, 10, 'wrong-turn')
    expect(send).not.toHaveBeenCalled()
    c.failed(2, 5, 10, 'turn')
    c.failed(2, 5, 10, 'turn')
    c.failed(3, 5, 10, 'turn')
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('render_failed')

    const expired = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
    expired.offer(offer)
    vi.advanceTimersByTime(1500)
    expired.finish()
    vi.advanceTimersByTime(121_000)              // ticketens levetid efter terminal er brugt
    expired.failed(2, 5, 10, 'turn')
    expect(send).toHaveBeenCalledTimes(1)
  } finally { vi.useRealTimers() }
})

it('retries an authenticated pending failure after terminal', async () => {
  const send = vi.fn().mockResolvedValueOnce(new Response(null, {status:425}))
    .mockResolvedValueOnce(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
  c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
  c.failed(2, 5, 10, 'turn')
  await Promise.resolve(); await Promise.resolve()
  c.finish()
  await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(2))
  expect(JSON.parse(send.mock.calls[1]![1].body).outcome).toBe('render_failed')
  c.close()
})

it('bounds retries when pending arrives after terminal and stops on close', async () => {
  vi.useFakeTimers()
  try {
    let resolveFirst!: (response: Response) => void
    const send = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { resolveFirst = resolve }))
      .mockResolvedValue(new Response(null, {status:425}))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
    c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
    c.failed(2, 5, 10, 'turn')
    c.finish()
    resolveFirst(new Response(null, {status:425}))
    await Promise.resolve(); await Promise.resolve()
    await vi.advanceTimersByTimeAsync(500)
    expect(send.mock.calls.length).toBeGreaterThan(1)
    c.close()
    const count = send.mock.calls.length
    await vi.advanceTimersByTimeAsync(5000)
    expect(send).toHaveBeenCalledTimes(count)
  } finally { vi.useRealTimers() }
})

it('does not abort an already sent rendered claim on normal completion', () => {
  const send = vi.fn().mockImplementation(() => new Promise<Response>(() => {}))
  const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send)
  c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
  c.mounted(2, 5, 10)
  c.finish()
  expect(send.mock.calls[0]![1].signal.aborted).toBe(false)
  c.close()
  expect(send.mock.calls[0]![1].signal.aborted).toBe(true)
})

it('retries a lost late response without inventing success', async () => {
  const onAccepted = vi.fn()
  const send = vi.fn().mockRejectedValueOnce(new Error('synthetic disconnect'))
    .mockResolvedValueOnce(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn', onAccepted)
  c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
  c.failed(2, 5, 10, 'turn')
  await Promise.resolve(); await Promise.resolve()
  expect(onAccepted).not.toHaveBeenCalled()
  c.finish()
  await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(2))
  await vi.waitFor(() => expect(onAccepted).toHaveBeenCalledWith('session'))
  c.close()
})

it('allows an in-flight terminal failure response beyond the retry deadline', async () => {
  vi.useFakeTimers()
  try {
    let resolve!: (response: Response) => void
    const send = vi.fn().mockImplementation(() => new Promise<Response>(done => { resolve = done }))
    const onAccepted = vi.fn()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn', onAccepted)
    c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
    c.failed(2, 5, 10, 'turn')
    c.finish()
    await vi.advanceTimersByTimeAsync(3000)
    expect(send.mock.calls[0]![1].signal.aborted).toBe(false)
    resolve(new Response(null, {status:204}))
    await Promise.resolve(); await Promise.resolve()
    expect(onAccepted).toHaveBeenCalledWith('session')
    c.close()
  } finally { vi.useRealTimers() }
})

it('bounds a terminal failure response wait', async () => {
  vi.useFakeTimers()
  try {
    const send = vi.fn().mockImplementation(() => new Promise<Response>(() => {}))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
    c.offer({ type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
      surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 })
    c.failed(2, 5, 10, 'turn')
    c.finish()
    await vi.advanceTimersByTimeAsync(12001)
    expect(send.mock.calls[0]![1].signal.aborted).toBe(true)
  } finally { vi.useRealTimers() }
})


describe('tilbuddet følger præsentationen, ikke modtagelsen (24/12-2026)', () => {
  const offer = { type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 }

  it('kvitterer en flade der først præsenteres længe efter at tilbuddet kom, mens kørslen er live', () => {
    let now = 0
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => now, 'turn')
    c.offer(offer)
    expect(c.status(2, 5, 10, 'turn')).toBe('afventer_praesentation')
    now = 19000                        // paceret tekst: fladen når først skærmen 19 s senere
    c.mounted(2, 5, 10, 'turn')
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
    expect(c.status(2, 5, 10, 'turn')).toBe('monteret')
  })

  it('kvitterer positivt EFTER runtime-terminal når fladen først præsenteres senere (inden ticketens levetid), og interactive_ready følger op', async () => {
    vi.useFakeTimers()
    try {
      const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
      const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
      c.offer(offer)
      c.finish()                                         // runtime-terminal
      vi.advanceTimersByTime(12_000)                     // præsentationen er først færdig 12 s senere
      c.mounted(2, 5, 10, 'turn')
      c.interactive(2, 5, 10, 'turn')
      c.mounted(2, 5, 10, 'turn')                        // duplikat
      await vi.advanceTimersByTimeAsync(0)
      expect(send.mock.calls.map(x => JSON.parse(x[1].body).outcome)).toEqual(['rendered', 'interactive_ready'])
    } finally { vi.useRealTimers() }
  })

  it('efter ticketens levetid er tilbuddet udløbet: ingen sen kvittering', () => {
    vi.useFakeTimers()
    try {
      const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
      const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
      c.offer(offer)
      c.finish()
      vi.advanceTimersByTime(121_000)
      c.mounted(2, 5, 10, 'turn')
      expect(send).not.toHaveBeenCalled()
    } finally { vi.useRealTimers() }
  })

  it('en flade der aldrig præsenteres (foldet) bliver ukendt EFTER ticketens levetid — og melder ALDRIG render_failed', () => {
    vi.useFakeTimers()
    try {
      const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
      const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => Date.now(), 'turn')
      c.offer(offer)
      c.finish()
      expect(c.status(2, 5, 10, 'turn')).toBe('afventer_praesentation')            // terminal alene gør den ikke ukendt
      vi.advanceTimersByTime(121_000)
      expect(c.status(2, 5, 10, 'turn')).toBe('ukendt')
      expect(send).not.toHaveBeenCalled()
    } finally { vi.useRealTimers() }
  })

  it('et faktisk render-fejl er `fejlet`, adskilt fra afventende og ukendt', () => {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => 0, 'turn')
    c.offer(offer)
    expect(c.status(2, 5, 10, 'turn')).toBe('afventer_praesentation')
    c.failed(2, 5, 10, 'turn')
    expect(c.status(2, 5, 10, 'turn')).toBe('fejlet')
    expect(c.status(9, 5, 10, 'turn')).toBe('ukendt')
    expect(c.status(2, 5, 10, 'andet-turn')).toBe('ukendt')
  })
})


describe('blok-register (attribution til den committede besked)', () => {
  it('kun egen tur, levende koordinator og gyldigt blokId giver attribution; registeret er begrænset', () => {
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', vi.fn(), () => 0, 'turn')
    c.noteBlock(3, 'blk_a'); c.noteBlock(-1, 'blk_neg'); c.noteBlock(1.5, 'blk_frac'); c.noteBlock(2, '')
    expect(c.attribution('blk_a')).toEqual({ ackTurn: 'turn', streamIndex: 3 })
    expect(c.attribution('blk_neg')).toBeUndefined()
    expect(c.attribution('blk_frac')).toBeUndefined()
    expect(c.attribution(undefined)).toBeUndefined()
    for (let i = 0; i < 300; i++) c.noteBlock(i, `blk_${i}`)
    expect(c.attribution('blk_299')).toBeUndefined()                     // loftet på 256 holder
    c.close()
    expect(c.attribution('blk_a')).toBeUndefined()
  })
})


describe('transport (24/12-2026: «Illegal invocation»)', () => {
  const offer = { type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 }

  /** Efterligner browserens `fetch`: kastes hvis den kaldes som metode på et objekt (this !== undefined). */
  const striktFetch = () => {
    const kald: string[] = []
    const f = function (this: unknown, _input: unknown, init?: RequestInit) {
      if (this !== undefined && this !== globalThis) throw new TypeError("Failed to execute 'fetch' on 'Window': Illegal invocation")
      kald.push(JSON.parse(String(init?.body)).outcome)
      return Promise.resolve(new Response(null, { status: 204 }))
    }
    return { f: f as unknown as typeof fetch, kald }
  }

  it('sender rendered og interactive_ready med en fetch der afviser metodekald', async () => {
    const { f, kald } = striktFetch()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', f, () => 0, 'turn')
    c.offer(offer)
    c.mounted(2, 5, 10, 'turn')
    c.interactive(2, 5, 10, 'turn')
    await new Promise(r => setTimeout(r, 0))
    expect(kald).toEqual(['rendered', 'interactive_ready'])
  })

  it('sender render_failed med en fetch der afviser metodekald', async () => {
    const { f, kald } = striktFetch()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', f, () => 0, 'turn')
    c.offer(offer)
    c.failed(2, 5, 10, 'turn')
    await Promise.resolve()
    expect(kald).toEqual(['render_failed'])
  })
})


describe('serialisering af interactive_ready efter rendered', () => {
  const offer = { type:'flade_ack_offer', session_id:'session', run_id:'run', connection_id:'c',
    surface_id:'surface', revision:1, nonce:'synthetic-nonce', block_index:2, start:5, end:10 }

  it('sender interactive_ready først når rendered-svaret er kommet, i den rækkefølge', async () => {
    let frigiv!: (r: Response) => void
    const udfald: string[] = []
    const send = vi.fn((_u: unknown, init?: RequestInit) => {
      const o = JSON.parse(String(init?.body)).outcome as string
      udfald.push(o)
      return o === 'rendered' ? new Promise<Response>(res => { frigiv = res }) : Promise.resolve(new Response(null, { status: 204 }))
    })
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send as unknown as typeof fetch, () => 0, 'turn')
    c.offer(offer)
    c.mounted(2, 5, 10, 'turn')
    c.interactive(2, 5, 10, 'turn')
    await Promise.resolve()
    expect(udfald).toEqual(['rendered'])                               // opfølgningen venter på rendered-svaret
    frigiv(new Response(null, { status: 204 }))
    await new Promise(r => setTimeout(r, 0))
    expect(udfald).toEqual(['rendered', 'interactive_ready'])
  })

  it('en tabt rendered-kvittering blokerer ikke opfølgningen for evigt, og lukning sender intet', async () => {
    const udfald: string[] = []
    const send = vi.fn((_u: unknown, init?: RequestInit) => {
      const o = JSON.parse(String(init?.body)).outcome as string
      udfald.push(o)
      return o === 'rendered' ? Promise.reject(new Error('net')) : Promise.resolve(new Response(null, { status: 204 }))
    })
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send as unknown as typeof fetch, () => 0, 'turn')
    c.offer(offer)
    c.mounted(2, 5, 10, 'turn')
    c.interactive(2, 5, 10, 'turn')
    await new Promise(r => setTimeout(r, 0))
    expect(udfald).toEqual(['rendered', 'interactive_ready'])
    const c2 = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send as unknown as typeof fetch, () => 0, 'turn')
    c2.offer(offer)
    c2.mounted(2, 5, 10, 'turn')
    c2.interactive(2, 5, 10, 'turn')
    c2.close()
    await new Promise(r => setTimeout(r, 0))
    expect(udfald.filter(x => x === 'interactive_ready')).toHaveLength(1)    // c2 sendte ikke efter close
  })
})
