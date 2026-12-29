import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { StreamProvider } from './StreamContext'
import { useStream } from '../hooks/useStream'

const cfg = { apiBaseUrl: 'http://local.invalid', authToken: null }
const wrapper = ({ children }: { children: ReactNode }) => <StreamProvider config={cfg}>{children}</StreamProvider>
function segment(id: string, reason = 'recovering', from = 0, to?: number) {
  const events = [
    { type: 'message_start', message: { id, model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } } },
    { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } },
    { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: id } },
    { type: 'content_block_stop', index: 0 },
    { type: 'message_delta', delta: { stop_reason: reason }, usage: { input_tokens: 0, output_tokens: 108 } },
    { type: 'message_stop' },
  ]
  return new Response(events.slice(from, to).map(e => 'event: ' + e.type + '\ndata: ' + JSON.stringify(e) + '\n\n').join(''),
    { headers: { 'Content-Type': 'text/event-stream', 'X-Run-Id': id } })
}

const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe.each(['chat', 'code'] as const)('planlagt fortsættelse i %s', mode => {
  async function begin(probe: (index: number) => unknown, initial = 'recovering', next = 'end_turn') {
    const urls: string[] = []
    let n = 0
    let nextAttempts = 0
    vi.stubGlobal('fetch', vi.fn(async (input: string, options?: RequestInit) => {
      const url = new URL(input)
      const path = url.pathname + url.search
      urls.push((options?.method ?? 'GET') + ' ' + path)
      if (path === '/chat/stream/v2') return initial === 'drop'
        ? segment('original', 'end_turn', 0, 3) : segment('original', initial)
      if (path.endsWith('/continuation')) return Response.json(await probe(++n))
      if (path.includes('/original/subscribe')) return initial === 'drop'
        ? segment('original', 'end_turn', 3) : segment('original')
      if (path.includes('/next/subscribe')) {
        if (next === 'lateRelay') return ++nextAttempts === 1
          ? new Response(null, { status: 404 }) : segment('next', 'end_turn')
        if (next === 'drop') return url.searchParams.get('from_idx') === '0'
          ? segment('next', 'end_turn', 0, 3) : segment('next', 'end_turn', 3)
        if (next === 'stale') return segment('original')
        if (next === 'pruned') return new Response(null, { status: 410 })
        if (next === 'hold') return new Response(new ReadableStream())
        return segment('next', next)
      }
      if (path.includes('/active-runs')) return Response.json({ sessions: [{ session_id: 's', run_id: 'unrelated' }] })
      return Response.json({})
    }))
    const { result, unmount } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's', mode }) })
    await tick(64)
    const follows = () => urls.filter(x => x.includes('/subscribe'))
    return { result, unmount, urls, follows }
  }

  it('afspiller aldrig den gamle historik eller melder netfejl under ventetiden', async () => {
    const { result, urls, follows } = await begin(() => ({ state: 'pending' }))
    await tick(8000)
    expect(follows()).toEqual([])
    expect(result.current.status).toBe('working')
    expect(result.current.turSlut).toBeNull()
    expect(result.current.blocks).toMatchObject([{ text: 'original' }])
    expect(urls.filter(u => u.startsWith('POST'))).toHaveLength(1)
  })
  it.each([1, 3])('følger kun bekræftet næste run efter %i opslag', async count => {
    const { result, urls, follows } = await begin(i => i < count ? { state: 'pending' } : { state: 'successor', run_id: 'next' })
    await tick(10000)
    expect(follows()).toEqual(['GET /chat/runs/next/subscribe?from_idx=0'])
    expect(result.current.status).toBe('done')
    expect(result.current.activeRunId).toBe('next')
    expect(urls.filter(u => u.startsWith('POST'))).toHaveLength(1)
  })
  it('standser ved manglende fremskridt uden at gensende', async () => {
    const { result, urls, follows } = await begin(() => ({ state: 'successor', run_id: 'original' }))
    await tick(120000)
    const probes = () => urls.filter(x => x.endsWith('/continuation'))
    expect(probes()).toHaveLength(7)
    await tick(120000)
    expect(probes()).toHaveLength(7)
    expect(follows()).toEqual([])
    expect(result.current.status).toBe('error')
    expect(result.current.streamError?.code).toBe('continuation_unconfirmed')
  })
  it.each(['pending', 'failed_terminal'])('genstarter ikke indikatoren efter lukning af beskeden om %s', async state => {
    const { result, follows } = await begin(() => ({ state }))
    await tick(120000)
    expect(result.current.status).toBe('error')
    if (state === 'failed_terminal') expect(result.current.streamError?.message).toContain('mislykkedes')
    act(() => result.current.clearError())
    await tick(3000)
    expect(result.current.status).toBe('done')
    expect(follows()).toHaveLength(0)
  })
  it('afviser en cyklus tilbage til det første segment', async () => {
    const { result, follows } = await begin(i => ({ state: 'successor', run_id: i === 1 ? 'next' : 'original' }), 'recovering', 'recovering')
    await tick(100000)
    expect(follows()).toEqual(['GET /chat/runs/next/subscribe?from_idx=0'])
    expect(result.current.status).toBe('error')
  })
  it('ignorerer et forsinket opslag efter stop', async () => {
    let finish!: (data: unknown) => void
    const { result, follows } = await begin(() => new Promise(resolve => { finish = resolve }))
    await tick(1200)
    await act(async () => result.current.abort())
    finish({ state: 'successor', run_id: 'next' })
    await tick(12000)
    expect(follows()).toEqual([])
    expect(result.current.status).toBe('done')
  })
  it('ignorerer et gammelt replay selv på efterfølgerens adresse', async () => {
    const { result, follows } = await begin(() => ({ state: 'successor', run_id: 'next' }), 'recovering', 'stale')
    await tick(120000)
    expect(follows()).toHaveLength(1)
    expect(result.current.status).toBe('error')
    expect(result.current.blocks).toMatchObject([{ text: 'original' }])
  })
  it('lukker ved en bekræftet afsluttet fortsættelse uden log', async () => {
    const { result, urls, follows } = await begin(i => i === 1 ? { state: 'successor', run_id: 'next' }
      : { state: 'completed' }, 'recovering', 'pruned')
    await tick(5000)
    expect(result.current.status).toBe('done')
    expect(follows()).toHaveLength(1)
    expect(urls).toContain('GET /chat/sessions/s/runs/next/continuation')
  })
  it('retter et udtrykkeligt stop mod den kørende efterfølger', async () => {
    const { result, urls } = await begin(() => ({ state: 'successor', run_id: 'next' }), 'recovering', 'hold')
    await tick(2000)
    await act(async () => result.current.abort())
    await tick(5000)
    expect(urls.filter(u => u.endsWith('/cancel'))).toEqual(['POST /chat/runs/next/cancel'])
    expect(result.current.status).toBe('done')
  })
  it('venter kort hvis journalen bekræfter et nyt id før relæet kender det', async () => {
    const { result, urls, follows } = await begin(() => ({ state: 'successor', run_id: 'next' }), 'recovering', 'lateRelay')
    await tick(5000)
    expect(follows()).toEqual(Array(2).fill('GET /chat/runs/next/subscribe?from_idx=0'))
    expect(urls.filter(u => u.startsWith('POST'))).toHaveLength(1)
    expect(result.current.status).toBe('done')
  })
  it('genoptager et netbrud på første segment med den modtagne position', async () => {
    const { result, urls, follows } = await begin(() => ({}), 'drop')
    await tick(12000)
    expect(follows()).toEqual(['GET /chat/runs/original/subscribe?from_idx=3'])
    expect(urls.some(u => u.endsWith('/continuation'))).toBe(false)
    expect(urls.filter(u => u.startsWith('POST'))).toHaveLength(1)
    expect(result.current.status).toBe('done')
    expect(result.current.blocks).toMatchObject([{ text: 'original' }])
  })
  it('genoptager en afbrudt efterfølger på dens egen position', async () => {
    const { result, urls, follows } = await begin(() => ({ state: 'successor', run_id: 'next' }), 'recovering', 'drop')
    await tick(12000)
    expect(follows()).toEqual(['GET /chat/runs/next/subscribe?from_idx=0', 'GET /chat/runs/next/subscribe?from_idx=3'])
    expect(urls.filter(u => u.startsWith('POST'))).toHaveLength(1)
    expect(result.current.status).toBe('done')
    expect(result.current.blocks).toMatchObject([{ text: 'next' }])
  })
  it('slutter normalt uden nye opslag', async () => {
    const { result, urls } = await begin(() => ({}), 'end_turn')
    await tick(10000)
    expect(result.current.status).toBe('done')
    expect(urls.some(u => /subscribe|continuation/.test(u))).toBe(false)
  })
})
