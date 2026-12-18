import { describe, expect, it, vi } from 'vitest'
import * as desk from './widgetLive'
import * as mobile from '../../../mobile/src/lib/widgetLive'

for (const [name, client] of [['Desk', desk], ['mobile', mobile]] as const) {
  describe(`${name} live frame isolation`, () => {
    it('keeps instance in the sandbox envelope', () => {
      const frame = { kilde: 'system', instans: 'ours', revision: 1, type: 'heartbeat' as const }
      expect(client.tilSandkasseRamme(frame)).toMatchObject({ instans: 'ours' })
    })

    it('rejects foreign/missing identity before epoch, revision and heartbeat handling', async () => {
      const frames = [
        { kilde: 'system', instans: 'ours', epoch: 'one', revision: 5, data: { n: 5 } },
        { kilde: 'system', instans: 'other', epoch: 'evil', revision: 900, data: { bad: true } },
        { kilde: 'heartbeat', instans: 'ours', epoch: 'one', revision: 901, data: { bad: true } },
        { kilde: 'system', revision: 902, data: { bad: true } },
        { kilde: 'system', instans: 'other', revision: 902, type: 'heartbeat' },
        { kilde: 'system', instans: 'ours', epoch: 'one', revision: 6, data: { n: 6 } },
      ]
      vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response(
        frames.map(r => `data: ${JSON.stringify(r)}\n\n`).join(''),
        { headers: { 'Content-Type': 'text/event-stream' } },
      )))
      const seen: unknown[] = []
      const ctrl = client.streamWidgetLive({ apiBaseUrl: 'http://example.test' }, 'system', 'ours', r => seen.push(r))
      try {
        await vi.waitFor(() => expect(seen).toContainEqual(frames[5]))
        expect(seen).toEqual([frames[0], frames[5]])
      } finally {
        ctrl.abort()
        vi.unstubAllGlobals()
      }
    })
  })
}

for (const [name, client] of [['Desk', desk], ['mobile', mobile]] as const) {
  it(`${name}: reconnect rejects duplicate/out-of-order frames and resumes with the last revision`, async () => {
    vi.useFakeTimers()
    const frame = (epoch: string, revision: number) => ({ kilde: 'system', instans: 'ours', epoch, revision, type: 'data', data: { revision } })
    const sse = (frames: unknown[]) => new Response(frames.map(r => `data: ${JSON.stringify(r)}\n\n`).join(''))
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(sse([frame('one', 5), frame('one', 5), frame('one', 4)]))
      .mockResolvedValueOnce(sse([frame('one', 5), frame('one', 4), frame('one', 6), frame('two', 1)]))
      .mockImplementation(() => new Promise(() => {}))
    vi.stubGlobal('fetch', fetchMock)
    const seen: unknown[] = []
    const ctrl = client.streamWidgetLive({ apiBaseUrl: 'http://example.test' }, 'system', 'ours', r => seen.push(r))
    try {
      await vi.advanceTimersByTimeAsync(1000)
      expect(seen).toEqual([frame('one', 5), frame('one', 6), frame('two', 1)])
      const retry = new URL(String(fetchMock.mock.calls[1]?.[0]))
      expect(retry.searchParams.get('epoch')).toBe('one')
      expect(retry.searchParams.get('siden_revision')).toBe('5')
    } finally {
      ctrl.abort()
      vi.unstubAllGlobals()
      vi.useRealTimers()
    }
  })

  it(`${name}: abort stops delivery even if an outstanding read resolves afterward`, async () => {
    let deliver!: (value: Uint8Array) => void
    const body = new ReadableStream<Uint8Array>({ start(controller) { deliver = value => controller.enqueue(value) } })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response(body)))
    const seen: unknown[] = []
    const status: string[] = []
    const ctrl = client.streamWidgetLive({ apiBaseUrl: 'http://example.test' }, 'system', 'ours', r => seen.push(r), s => status.push(s))
    try {
      await vi.waitFor(() => expect(status).toContain('forbundet'))
      ctrl.abort()
      deliver(new TextEncoder().encode('data: {"kilde":"system","instans":"ours","revision":1,"data":{}}\n\n'))
      await new Promise(resolve => setTimeout(resolve, 10))
      expect(seen).toEqual([])
    } finally {
      ctrl.abort()
      vi.unstubAllGlobals()
    }
  })
}

for (const [name, client] of [['Desk', desk], ['mobile', mobile]] as const) {
  it(`${name}: stale and unknown-epoch heartbeats cannot refresh the subscription`, async () => {
    const data = { kilde: 'system', instans: 'ours', epoch: 'one', revision: 5, type: 'data', data: { n: 5 } }
    const heartbeat = { kilde: 'system', instans: 'ours', epoch: 'one', revision: 5, type: 'heartbeat' }
    const frames = [data, { ...heartbeat, revision: 4 }, { ...heartbeat, epoch: 'unknown' }, heartbeat]
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response(frames.map(r => `data: ${JSON.stringify(r)}\n\n`).join(''))))
    const seen: unknown[] = []
    const ctrl = client.streamWidgetLive({ apiBaseUrl: 'http://example.test' }, 'system', 'ours', r => seen.push(r))
    try {
      await vi.waitFor(() => expect(seen).toContainEqual(heartbeat))
      expect(seen).toEqual([data, heartbeat])
    } finally {
      ctrl.abort()
      vi.unstubAllGlobals()
    }
  })
}
