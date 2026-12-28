import {
  RenderAckCoordinator,
  hentEllerOpretRenderAck,
  hentRenderAck,
  jarvisUiFences,
  medOprindeligtIndeks,
  saetRenderAck,
  type FladeIdentitet,
} from './renderAck'
import { renderAckHeaders } from './sseProtocol'

// Den aktive koordinator er modul-global (én levende strøm): ryd den mellem
// tests, så en tur-koordinator fra én test ikke genbruges af den næste.
afterEach(() => { saetRenderAck(null) })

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

  it('gentaget tilbud efter forbrug giver ikke en anden rendered (Codex #58)', async () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    const o = offer()
    c.offer(o)
    expect(c.mounted(identitet())).toBe(true)
    // Samme tilbud igen efter forbrug + mount via span/turn-vejen:
    // dedup må se accepterede tilbud, ikke kun ventende.
    c.offer({ ...o })
    expect(c.mounted(2, 5, 10)).toBe(false)
    expect(c.mounted(identitet())).toBe(false)
    expect(sendt.map(b => b.outcome)).toEqual(['rendered'])
    // interactive_ready på det forbrugte tilbud blokeres ikke af dedup.
    expect(c.interactive(identitet())).toBe(true)
    await Promise.resolve(); await Promise.resolve()
    expect(sendt.map(b => b.outcome)).toEqual(['rendered', 'interactive_ready'])
  })

  it('subscribe-mount + to ens tilbud giver kun én rendered (Codex #58)', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    const afmeld = c.subscribe(() => { c.mounted(identitet()) })
    c.offer(offer())
    c.offer(offer())
    afmeld()
    expect(sendt.map(b => b.outcome)).toEqual(['rendered'])
  })

  it('friskt tilbud efter reconnect kvitteres, genafspilning af dødt tilbud afvises', () => {
    const sendt: Record<string, unknown>[] = []
    const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
    c.offer(offer({ connection_id: 'c1', nonce: 'n1' }))
    expect(c.mounted(identitet())).toBe(true)
    c.reconnect()
    // Genafspilning af den døde forbindelses tilbud: dublet, afvises.
    c.offer(offer({ connection_id: 'c1', nonce: 'n1' }))
    expect(c.mounted(identitet())).toBe(false)
    // Friskt tilbud på ny forbindelse (ny connection+nonce): kvitteres.
    c.reconnect()
    c.offer(offer({ connection_id: 'c2', nonce: 'n2' }))
    expect(c.mounted(identitet())).toBe(true)
    expect(sendt.map(b => `${b.connection_id}:${b.outcome}`)).toEqual(['c1:rendered', 'c2:rendered'])
  })

  it('hentEllerOpretRenderAck genbruger aktiv instans til samme session', () => {
    const send = okSvar()
    const tur = new RenderAckCoordinator('http://t', 'tok', 'session', send as never, () => 0, 'tur-1')
    expect(hentRenderAck()).toBe(tur)
    // Follow/genoptag-vejen får SAMME instans som tur-koordinatoren.
    expect(hentEllerOpretRenderAck(config, 'session')).toBe(tur)
    // Fremmed session erstatter; terminal erstattes også.
    const anden = hentEllerOpretRenderAck(config, 'anden-session')
    expect(anden).not.toBe(tur)
    anden.finish()
    expect(hentEllerOpretRenderAck(config, 'anden-session')).not.toBe(anden)
    tur.close()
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

const tilbud = { type: 'flade_ack_offer', session_id: 'session', run_id: 'run', connection_id: 'c',
  surface_id: 'surface', revision: 1, nonce: 'synthetic-nonce', block_index: 2, start: 5, end: 10 }
const okSvar = () => jest.fn().mockResolvedValue({ status: 204 } as Response)

describe('mobil render-ack-koordinator', () => {
  it('rapporterer kun det tilbudte span, og forbruger nonce én gang (rigtig body + bearer)', () => {
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send as never)
    c.offer(tilbud)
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
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer(tilbud)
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
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer(tilbud)
    c.failed(2, 5, 10)
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('render_failed')
    c.close()
  })

  it('afviser tilbud for en anden session, uden token og forkert revision', () => {
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never)
    c.offer({ ...tilbud, session_id: 'andet' })
    c.offer({ ...tilbud, revision: 2 })
    c.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
    const d = new RenderAckCoordinator('http://t', '', 'session', send as never)
    d.offer(tilbud); d.mounted(2, 5, 10)
    expect(send).not.toHaveBeenCalled()
  })

  it('en anden turs span kvitterer ikke', () => {
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never, () => 0, 'tur-1')
    c.offer(tilbud)
    c.mounted(2, 5, 10, 'tur-2')
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10, 'tur-1')
    expect(send).toHaveBeenCalledTimes(1)
  })
})

describe('merge: main-kæde og PR-binding på samme koordinator', () => {
  it('tur-koordinatoren (main) er den aktive og accepterer identitets-kvittering (PR)', () => {
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never, () => 0, 'tur-1')
    // renderAckStore-vejen og hentRenderAck-vejen rammer samme instans.
    expect(hentRenderAck()).toBe(c)
    c.offer(tilbud)
    // Span/turn-vejen med forkert turn kvitterer ikke; identitets-vejen
    // med forkert run heller ikke. Den rigtige identitet gør.
    expect(c.mounted(2, 5, 10, 'tur-2')).toBe(false)
    expect(c.mounted(identitet({ runId: 'andet-run' }))).toBe(false)
    expect(send).not.toHaveBeenCalled()
    expect(c.mounted(identitet())).toBe(true)
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body)).toMatchObject({
      outcome: 'rendered', surface_id: 'surface', nonce: 'synthetic-nonce',
    })
    c.close()
    expect(hentRenderAck()).toBeNull()
  })

  it('reconnect ugyldiggør også span/turn-vejens tilbud, nyt tilbud kvitteres', () => {
    const send = okSvar()
    const c = new RenderAckCoordinator('http://t', 'tok', 'session', send as never, () => 0, 'tur-1')
    c.offer({ ...tilbud, connection_id: 'c1', nonce: 'n1' })
    c.reconnect()
    expect(c.mounted(2, 5, 10, 'tur-1')).toBe(false)
    expect(send).not.toHaveBeenCalled()
    c.offer({ ...tilbud, connection_id: 'c2', nonce: 'n2' })
    expect(c.mounted(2, 5, 10, 'tur-1')).toBe(true)
    expect(JSON.parse(send.mock.calls[0]![1].body)).toMatchObject({
      connection_id: 'c2', nonce: 'n2', outcome: 'rendered',
    })
    c.close()
  })

  it('finish lukker ikke mellem rendered og interactive_ready', async () => {
    jest.useFakeTimers()
    try {
      const sendt: Record<string, unknown>[] = []
      const c = new RenderAckCoordinator(config, 'session', async b => { sendt.push(b) })
      c.offer(offer())
      expect(c.mounted(identitet())).toBe(true)
      // Terminal mens interactive_ready endnu ikke er meldt: nådetiden
      // skal holde koordinatoren levende, ikke lukke den med det samme.
      c.finish()
      jest.advanceTimersByTime(60_000)
      expect(c.interactive(identitet())).toBe(true)
      await Promise.resolve(); await Promise.resolve()
      expect(sendt.map(b => b.outcome)).toEqual(['rendered', 'interactive_ready'])
      c.close()
    } finally {
      jest.useRealTimers()
    }
  })
})
