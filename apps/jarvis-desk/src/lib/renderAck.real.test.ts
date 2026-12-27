import { describe, expect, it } from 'vitest'
import { writeFileSync } from 'node:fs'
import { RenderAckCoordinator } from './renderAck'

/**
 * Køres KUN af tests/test_flade_render_ack_real_client.py: den rigtige RenderAckCoordinator mod en rigtig HTTP-server
 * (isoleret API, rigtig /chat/render-ack-rute). Springes over uden RA_URL, så den almindelige suite ikke berøres.
 * Hver POST noteres med tidspunkt og status, så genforsøgene kan læses som en tidslinje.
 */
const url = process.env.RA_URL
describe.skipIf(!url)('rigtig klient mod rigtig server: 425-genforsøg', () => {
  it('sender render_failed, får 425 før terminal og genforsøger indtil 204', async () => {
    const offer = JSON.parse(process.env.RA_OFFER!)
    const t0 = Date.now()
    const tidslinje: { t: number; status: number | string }[] = []
    const send = (async (input: Parameters<typeof fetch>[0], init?: RequestInit) => {
      try {
        const svar = await fetch(input, init)
        tidslinje.push({ t: Date.now() - t0, status: svar.status })
        return svar
      } catch (e) {
        tidslinje.push({ t: Date.now() - t0, status: `fejl:${String(e)}` })
        throw e
      }
    }) as typeof fetch
    let accepteret = 0
    const c = new RenderAckCoordinator(url!, process.env.RA_TOKEN!, offer.session_id, send, () => 0, 'turn-a', () => { accepteret++ })
    c.offer(offer)
    c.failed(offer.block_index, offer.start, offer.end, 'turn-a')
    await new Promise(r => setTimeout(r, 150))      // første forsøg: serveren er ikke terminal endnu → 425
    c.finish()                                      // klientens runtime-terminal: genforsøg hver 100 ms begynder
    const grænse = Date.now() + 15000
    while (Date.now() < grænse && !tidslinje.some(x => x.status === 204)) await new Promise(r => setTimeout(r, 25))
    await new Promise(r => setTimeout(r, 400))      // vent så et eventuelt dobbeltforsøg ville vise sig
    c.close()
    writeFileSync(process.env.RA_OUT!, JSON.stringify({ tidslinje, accepteret }))
    expect(tidslinje.some(x => x.status === 204)).toBe(true)
  }, 30000)
})
