import { RenderAckCoordinator, jarvisUiFences } from './renderAck'

const config = { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' }
const offer = (over: Record<string, unknown> = {}) => ({
  type: 'flade_ack_offer', session_id: 'session', run_id: 'run',
  connection_id: 'c', surface_id: 's', revision: 1, nonce: 'n',
  block_index: 2, start: 5, end: 10, ...over,
})

describe('RenderAckCoordinator (mobil)', () => {
  it('kvitterer rendered kun ved entydigt span-match', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    c.mounted({ blockIndex: 2, start: 0, end: 10 })
    expect(sendt).toHaveLength(0)
    c.mounted({ blockIndex: 2, start: 5, end: 10 })
    expect(sendt).toHaveLength(1)
    expect(sendt[0]).toMatchObject({ outcome: 'rendered', surface_id: 's', nonce: 'n' })
    // Samme span igen: tilbuddet er forbrugt, ingen dublet.
    c.mounted({ blockIndex: 2, start: 5, end: 10 })
    expect(sendt).toHaveLength(1)
  })

  it('afviser tilbud til en anden session eller med forkert revision', () => {
    const sendt: unknown[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ session_id: 'anden' }))
    c.offer(offer({ revision: 2 }))
    c.mounted({ blockIndex: 2, start: 5, end: 10 })
    expect(sendt).toHaveLength(0)
  })

  it('interactive_ready foelger rendered, aldrig foer', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    c.interactive({ blockIndex: 2, start: 5, end: 10 })
    expect(sendt).toHaveLength(0)
    c.mounted({ blockIndex: 2, start: 5, end: 10 })
    c.interactive({ blockIndex: 2, start: 5, end: 10 })
    await Promise.resolve(); await Promise.resolve()
    expect(sendt.map(b => b.outcome)).toEqual(['rendered', 'interactive_ready'])
  })

  it('render_failed forbruger tilbuddet', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    c.failed({ blockIndex: 2, start: 5, end: 10 })
    c.mounted({ blockIndex: 2, start: 5, end: 10 })
    expect(sendt.map(b => b.outcome)).toEqual(['render_failed'])
  })
})

describe('jarvisUiFences', () => {
  it('finder hele fences med span, ignorerer halve', () => {
    const tekst = 'Hej\n```jarvis-ui\n{"type":"box"}\n```\nslut'
    const fences = jarvisUiFences(tekst)
    expect(fences).toHaveLength(1)
    expect(tekst.slice(fences[0]!.start, fences[0]!.end)).toContain('jarvis-ui')
    expect(fences[0]!.code).toContain('"box"')
    expect(jarvisUiFences('```jarvis-ui\n{"type":"box"}')).toHaveLength(0)
  })
})
