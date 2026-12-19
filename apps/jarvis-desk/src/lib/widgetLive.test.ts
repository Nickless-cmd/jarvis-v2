import { describe, expect, it, vi } from 'vitest'
import { laesLiveDeskriptor, streamWidgetLive } from './widgetLive'

/** Broen er ikke kosmetik: den er den eneste vej data kan naa en flade, fordi
 *  sandkassen ikke har netvaerk. Testene her beviser de tre ting der goer den
 *  sikker og levende: deskriptoren laeses kun fra serverens tag, data kommer som
 *  strukturerede rammer, og en foraeldet revision overskriver ikke en nyere. */

describe('laesLiveDeskriptor', () => {
  it('laeser kilde og stale-graense fra serverens tag', () => {
    const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"run-1.abc","stale_efter_s":12}</script>'
    expect(laesLiveDeskriptor(html)).toEqual({
      kilde: 'system', instans: 'run-1.abc', stale_efter_s: 12,
    })
  })

  it('uden deskriptor er fladen ikke levende — og det er ikke en fejl', () => {
    expect(laesLiveDeskriptor('<p>kun html</p>')).toBeNull()
  })

  it('ugyldig JSON giver null frem for at kaste', () => {
    expect(laesLiveDeskriptor('<script type="application/json" id="jarvis-live">{ikke json}</script>')).toBeNull()
  })

  it('manglende stale-graense falder tilbage til 20', () => {
    const html = '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"run-1.abc"}</script>'
    expect(laesLiveDeskriptor(html)?.stale_efter_s).toBe(20)
  })

  it('en deskriptor uden instans afvises — stroemmen kan ikke bindes til fladen', () => {
    const html = '<script type="application/json" id="jarvis-live">{"kilde":"system"}</script>'
    expect(laesLiveDeskriptor(html)).toBeNull()
  })

  it('tom kilde afvises', () => {
    const html = '<script type="application/json" id="jarvis-live">{"kilde":"  "}</script>'
    expect(laesLiveDeskriptor(html)).toBeNull()
  })
})

describe('streamWidgetLive', () => {
  const sseSvar = (rammer: unknown[]) =>
    new Response(
      rammer.map((r) => `data: ${JSON.stringify(r)}\n\n`).join(''),
      { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
    )

  it('kalder onRamme for hver ramme og springer foraeldede revisioner over', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      sseSvar([
        { kilde: 'system', instans: 'inst-1', revision: 3, data: { load1: 0.5 } },
        { kilde: 'system', instans: 'inst-1', revision: 2, data: { load1: 9 } }, // foraeldet
        { kilde: 'system', instans: 'inst-1', revision: 4, data: { load1: 0.7 } },
      ]),
    )
    vi.stubGlobal('fetch', fetchMock)
    const set: unknown[] = []
    const ctrl = streamWidgetLive({ apiBaseUrl: 'http://x' }, 'system', 'inst-1', (r) => set.push(r))
    await vi.waitFor(() => expect(set.length).toBe(2))
    ctrl.abort()
    expect(set).toEqual([
      { kilde: 'system', instans: 'inst-1', revision: 3, data: { load1: 0.5 } },
      { kilde: 'system', instans: 'inst-1', revision: 4, data: { load1: 0.7 } },
    ])
    vi.unstubAllGlobals()
  })

  it('sender token som Authorization — fladen selv ser det aldrig', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(sseSvar([]))
    vi.stubGlobal('fetch', fetchMock)
    const ctrl = streamWidgetLive({ apiBaseUrl: 'http://x', authToken: 'tok' }, 'system', 'inst-1', () => {})
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled())
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tok')
    ctrl.abort()
    vi.unstubAllGlobals()
  })

  it('en uparsebar ramme lukker ikke broen', async () => {
    const sseSvarRaa = new Response('data: {ikke json}\n\ndata: {"kilde":"system","instans":"inst-1","revision":1,"data":{}}\n\n', {
      status: 200,
      headers: { 'Content-Type': 'text/event-stream' },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(sseSvarRaa))
    const set: unknown[] = []
    const ctrl = streamWidgetLive({ apiBaseUrl: 'http://x' }, 'system', 'inst-1', (r) => set.push(r))
    await vi.waitFor(() => expect(set.length).toBe(1))
    ctrl.abort()
    vi.unstubAllGlobals()
  })
})

it('stops and reports revocation without forwarding it to the widget', async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(
    'data: {"kilde":"system","instans":"inst-1","revision":0,"type":"revoked"}\n\n',
    { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
  ))
  vi.stubGlobal('fetch', fetchMock)
  const frames: unknown[] = []
  const status: string[] = []
  const ctrl = streamWidgetLive({ apiBaseUrl: 'http://x', authToken: 'tok' }, 'system', 'inst-1', r => frames.push(r), s => status.push(s), 'att-1')
  await vi.waitFor(() => expect(status).toContain('revoked'))
  expect(frames).toEqual([])
  const calls = fetchMock.mock.calls as unknown as [string][]
  expect(new URL(calls[0]?.[0] ?? '').searchParams.get('attachment')).toBe('att-1')
  ctrl.abort()
  vi.unstubAllGlobals()
})
