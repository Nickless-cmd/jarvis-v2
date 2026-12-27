import { RenderAckCoordinator } from './renderAck'

const offer = { type: 'flade_ack_offer', session_id: 'session', run_id: 'run', connection_id: 'c',
  surface_id: 'surface', revision: 1, nonce: 'synthetic-nonce', block_index: 2, start: 5, end: 10 }
const ok = () => jest.fn().mockResolvedValue({ status: 204 } as Response)

describe('mobil render-ack-koordinator', () => {
  it('rapporterer kun det tilbudte span, og forbruger nonce én gang (rigtig body + bearer)', () => {
    const send = ok()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send as never)
    c.offer(offer)
    c.mounted(2, 5, 9)
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10)
    c.mounted(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(1)
    const [url, init] = send.mock.calls[0]!
    expect(url).toBe('http://t/chat/render-ack')
    expect(init.method).toBe('POST')
    expect(init.headers.Authorization).toBe('Bearer synthetic-token')
    expect(JSON.parse(init.body)).toEqual({ session_id: 'session', run_id: 'run', connection_id: 'c',
      surface_id: 'surface', revision: 1, nonce: 'synthetic-nonce', outcome: 'rendered' })
  })

  it('interactive_ready kun efter rendered, med samme nonce, og kun én gang', async () => {
    const send = ok()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer(offer)
    c.interactive(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10)
    c.interactive(2, 5, 10)
    await new Promise(r => setTimeout(r, 0))
    expect(send).toHaveBeenCalledTimes(2)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
    expect(JSON.parse(send.mock.calls[1]![1].body)).toMatchObject({ outcome: 'interactive_ready', nonce: 'synthetic-nonce' })
    c.interactive(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(2)
    c.close()
  })

  it('render_failed sendes som egen udfald', () => {
    const send = ok()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer(offer)
    c.failed(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('render_failed')
    c.close()
  })

  it('afviser tilbud for en anden session, uden token og forkert revision', () => {
    const send = ok()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer({ ...offer, session_id: 'andet' })
    c.offer({ ...offer, revision: 2 })
    c.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    const d = new RenderAckCoordinator('http://t', '', 'session', send as never)
    d.offer(offer); d.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
  })

  it('en anden turs span kvitterer ikke', () => {
    const send = ok()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never, () => 0, 'tur-1')
    c.offer(offer)
    c.mounted(2, 5, 10, 'tur-2')
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10, 'tur-1')
    expect(send).toHaveBeenCalledTimes(1)
  })
})
