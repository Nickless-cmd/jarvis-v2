import {
  RenderAckCoordinator,
  jarvisUiFences,
  medOprindeligtIndeks,
  type FladeIdentitet,
} from './renderAck'
import { renderAckHeaders } from './sseProtocol'

const config = { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' }
const offer = (over: Record<string, unknown> = {}) => ({
  type: 'flade_ack_offer', session_id: 'session', run_id: 'run',
  connection_id: 'c', surface_id: 's', revision: 1, nonce: 'n',
  block_index: 2, start: 5, end: 10, ...over,
})
const identitet = (over: Partial<FladeIdentitet> = {}): FladeIdentitet => ({
  sessionId: 'session', runId: 'run', blockIndex: 2, start: 5, end: 10, ...over,
})

describe('renderAckHeaders', () => {
  it('annoncerer X-Jarvis-Render-Ack: v1 kun for en interesseret klient', () => {
    expect(renderAckHeaders(true)).toEqual({ 'X-Jarvis-Render-Ack': 'v1' })
    expect(renderAckHeaders(false)).toEqual({})
  })
})

describe('RenderAckCoordinator (mobil)', () => {
  it('kvitterer rendered kun ved entydigt identitets-match', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    expect(c.mounted(identitet({ start: 0 }))).toBe(false)
    expect(sendt).toHaveLength(0)
    expect(c.mounted(identitet())).toBe(true)
    expect(sendt).toHaveLength(1)
    expect(sendt[0]).toMatchObject({ outcome: 'rendered', surface_id: 's', nonce: 'n' })
    // Samme identitet igen: tilbuddet er forbrugt, ingen dublet.
    expect(c.mounted(identitet())).toBe(false)
    expect(sendt).toHaveLength(1)
  })

  it('mount af B kvitterer ikke A: session og run binder, ikke kun span', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    // Samme span, anden session eller andet run: en anden flade.
    expect(c.mounted(identitet({ sessionId: 'anden' }))).toBe(false)
    expect(c.mounted(identitet({ runId: 'andet-run' }))).toBe(false)
    expect(c.failed(identitet({ runId: 'andet-run' }))).toBe(false)
    expect(sendt).toHaveLength(0)
    // Tilbuddet står stadig til den rigtige flade.
    expect(c.mounted(identitet())).toBe(true)
    expect(sendt.map(b => b.surface_id)).toEqual(['s'])
  })

  it('to flader med samme span i hver sin blok: kun den monterede kvitteres', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ surface_id: 'a', nonce: 'na', block_index: 1 }))
    c.offer(offer({ surface_id: 'b', nonce: 'nb', block_index: 2 }))
    expect(c.mounted(identitet({ blockIndex: 2 }))).toBe(true)
    expect(sendt.map(b => b.surface_id)).toEqual(['b'])
  })

  it('afviser tilbud til en anden session eller med forkert revision', () => {
    const sendt: unknown[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ session_id: 'anden' }))
    c.offer(offer({ revision: 2 }))
    expect(c.mounted(identitet())).toBe(false)
    expect(sendt).toHaveLength(0)
  })

  it('bindRun lukker for tilbud og kvitteringer fra et andet run', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    expect(c.bindRun('run')).toBe(true)
    expect(c.bindRun('andet-run')).toBe(false)
    c.offer(offer({ run_id: 'andet-run', surface_id: 'x', nonce: 'nx' }))
    expect(c.mounted(identitet({ runId: 'andet-run' }))).toBe(false)
    c.offer(offer())
    expect(c.mounted(identitet())).toBe(true)
    expect(sendt.map(b => b.surface_id)).toEqual(['s'])
  })

  it('mount foer tilbuddet kan proeves igen, naar tilbuddet ankommer', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    let varsler = 0
    const afmeld = c.subscribe(() => { varsler += 1 })
    expect(c.mounted(identitet())).toBe(false)
    c.offer(offer())
    expect(varsler).toBe(1)
    expect(c.mounted(identitet())).toBe(true)
    afmeld()
    expect(sendt).toHaveLength(1)
  })

  it('interactive_ready foelger rendered, aldrig foer', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    expect(c.interactive(identitet())).toBe(false)
    expect(sendt).toHaveLength(0)
    c.mounted(identitet())
    expect(c.interactive(identitet())).toBe(true)
    await Promise.resolve(); await Promise.resolve()
    expect(sendt.map(b => b.outcome)).toEqual(['rendered', 'interactive_ready'])
  })

  it('render_failed forbruger tilbuddet', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer())
    expect(c.failed(identitet())).toBe(true)
    expect(c.mounted(identitet())).toBe(false)
    expect(sendt.map(b => b.outcome)).toEqual(['render_failed'])
  })
})

describe('withoutPauseAsk: oprindeligt indeks overlever filtrering', () => {
  it('fladen efter den fjernede pause-blok kvitterer sit eget tilbud, ikke naboens', () => {
    // Strømmen: tekst, pause_and_ask, tekst med flade. withoutPauseAsk
    // fjerner pause-blokken fra visningen, så flade-blokken rykker fra
    // position 2 til position 1 i den viste liste.
    const blokke: Array<{ type: string; text?: string; name?: string }> = [
      { type: 'text', text: 'foer' },
      { type: 'tool_use', name: 'pause_and_ask' },
      { type: 'text', text: 'med flade' },
    ]
    const annoterede = medOprindeligtIndeks(blokke)
    const viste = annoterede.filter(b => b.name !== 'pause_and_ask')
    expect(viste).toHaveLength(2)
    expect(viste[1]!.oprindeligBlokIndeks).toBe(2)
    // Gen-annotering af den filtrerede liste må ikke overskrive indekset
    // med den nye position.
    expect(medOprindeligtIndeks(viste)[1]!.oprindeligBlokIndeks).toBe(2)
    // Ukendt-stemplet -1 (foreløbig tekst før commit) bevares og bliver
    // aldrig til positionen — ellers kvitterede den blok 0.
    expect(medOprindeligtIndeks([{ type: 'text', oprindeligBlokIndeks: -1 }])[0]!.oprindeligBlokIndeks).toBe(-1)

    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    // A: naboblokkens tilbud på det forskudte indeks, samme span.
    c.offer(offer({ surface_id: 'a', nonce: 'na', block_index: 1 }))
    // B: fladens eget tilbud på det oprindelige indeks.
    c.offer(offer({ surface_id: 'b', nonce: 'nb', block_index: 2 }))
    const id = identitet({ blockIndex: viste[1]!.oprindeligBlokIndeks })
    expect(c.mounted(id)).toBe(true)
    expect(sendt.map(b => b.surface_id)).toEqual(['b'])
  })
})

describe('reconnect: den doede forbindelses tilbud ugyldiggoeres', () => {
  it('ventende tilbud fra gammel forbindelse kan ikke kvitteres efter reconnect', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ connection_id: 'c1', surface_id: 'gammel', nonce: 'n1' }))
    c.reconnect()
    expect(c.mounted(identitet())).toBe(false)
    expect(sendt).toHaveLength(0)
    // Nyt tilbud på den nye forbindelse, samme flade: det kvitteres.
    c.offer(offer({ connection_id: 'c2', surface_id: 'ny', nonce: 'n2' }))
    expect(c.mounted(identitet())).toBe(true)
    expect(sendt).toMatchObject([{ surface_id: 'ny', connection_id: 'c2', outcome: 'rendered' }])
  })

  it('interactive_ready foelger aldrig op paa en doed forbindelses nonce', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ connection_id: 'c1', surface_id: 'gammel', nonce: 'n1' }))
    expect(c.mounted(identitet())).toBe(true)
    c.reconnect()
    // Forbrugt tilbud + rendered-maerke fra c1 er ugyldige nu.
    expect(c.interactive(identitet())).toBe(false)
    expect(c.interactive(identitet({ forbindelse: 'c1' }))).toBe(false)
    // Den stadig monterede flade kvitterer det nye tilbud og kan derefter
    // melde interactive_ready på den nye forbindelse.
    c.offer(offer({ connection_id: 'c2', surface_id: 'ny', nonce: 'n2' }))
    expect(c.interactive(identitet())).toBe(false)
    expect(c.mounted(identitet())).toBe(true)
    expect(c.interactive(identitet())).toBe(true)
    await Promise.resolve(); await Promise.resolve()
    expect(sendt.map(b => `${b.connection_id}:${b.outcome}`)).toEqual([
      'c1:rendered', 'c2:rendered', 'c2:interactive_ready',
    ])
  })

  it('tilbud fra en anden forbindelse end den bundne afvises', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ connection_id: 'c1', surface_id: 'a', nonce: 'na', block_index: 1 }))
    c.offer(offer({ connection_id: 'c2', surface_id: 'b', nonce: 'nb', block_index: 2 }))
    expect(c.mounted(identitet({ blockIndex: 2 }))).toBe(false)
    expect(c.mounted(identitet({ blockIndex: 1, forbindelse: 'c2' }))).toBe(false)
    expect(c.mounted(identitet({ blockIndex: 1, forbindelse: 'c1' }))).toBe(true)
    expect(sendt.map(b => b.surface_id)).toEqual(['a'])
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
