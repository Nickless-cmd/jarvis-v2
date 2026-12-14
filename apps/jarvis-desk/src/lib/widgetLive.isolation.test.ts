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
