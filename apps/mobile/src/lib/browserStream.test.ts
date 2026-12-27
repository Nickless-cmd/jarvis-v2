import {
  browserStreamUrl,
  bytesTilBase64,
  frameTilDataUri,
  openBrowserStream,
  tilSideKoord,
  type BrowserSocket,
} from './browserStream'

const config = { apiBaseUrl: 'https://api.example.dk/', authToken: 'tok' }

describe('browserStreamUrl', () => {
  it('https → wss + /ws/browser, samme kontrakt som PWA', () => {
    expect(browserStreamUrl(config)).toBe('wss://api.example.dk/ws/browser')
    expect(browserStreamUrl({ apiBaseUrl: 'http://localhost:8000', authToken: '' })).toBe(
      'ws://localhost:8000/ws/browser',
    )
  })
})

describe('bytesTilBase64', () => {
  it('matcher kendte vektorer inkl. padding', () => {
    const enc = (s: string) => bytesTilBase64(new TextEncoder().encode(s))
    expect(enc('')).toBe('')
    expect(enc('f')).toBe('Zg==')
    expect(enc('fo')).toBe('Zm8=')
    expect(enc('foo')).toBe('Zm9v')
    expect(enc('hello world')).toBe('aGVsbG8gd29ybGQ=')
  })
})

describe('frameTilDataUri', () => {
  it('binær frame bliver JPEG data-URI; tekst/tomt bliver null', () => {
    const bytes = new Uint8Array([0xff, 0xd8, 0xff])
    expect(frameTilDataUri(bytes.buffer)).toBe(
      `data:image/jpeg;base64,${bytesTilBase64(bytes)}`,
    )
    expect(frameTilDataUri('{"type":"tabs"}')).toBeNull()
    expect(frameTilDataUri(new ArrayBuffer(0))).toBeNull()
  })
})

describe('tilSideKoord', () => {
  it('skalerer tryk til frame-pixels og klamper til kanten', () => {
    expect(
      tilSideKoord(100, 50, { width: 400, height: 800 }, { width: 800, height: 1600 }),
    ).toEqual({ x: 200, y: 100 })
    expect(
      tilSideKoord(9999, -5, { width: 400, height: 800 }, { width: 800, height: 1600 }),
    ).toEqual({ x: 800, y: 0 })
  })
})

describe('openBrowserStream', () => {
  it('token i subprotokol, frames og faner skilles, input sendes som JSON', () => {
    let socket: BrowserSocket | null = null
    let url = ''
    let protokoller: string[] | undefined
    const sendt: string[] = []
    const frames: string[] = []
    const faner: unknown[] = []
    const statusser: string[] = []

    const strom = openBrowserStream(
      config,
      {
        onFrame: (uri) => frames.push(uri),
        onTabs: (f) => faner.push(f),
        onStatus: (s) => statusser.push(s),
      },
      (u, p) => {
        url = u
        protokoller = p
        socket = {
          send: (d) => sendt.push(d),
          close: () => {},
          binaryType: '',
          readyState: 1,
          onopen: null,
          onclose: null,
          onerror: null,
          onmessage: null,
        }
        return socket
      },
    )

    expect(url).toBe('wss://api.example.dk/ws/browser')
    // Tokenet i handshakets subprotokol — aldrig i URL'en (adgangslog).
    expect(protokoller).toEqual(['jarvis-bearer', 'tok'])
    expect(socket!.binaryType).toBe('arraybuffer')

    socket!.onopen!()
    socket!.onmessage!({ data: new Uint8Array([1, 2, 3]).buffer })
    socket!.onmessage!({
      data: JSON.stringify({ type: 'tabs', tabs: [{ id: 0, url: 'https://x.dk', titel: 'X', aktiv: true, kanTilbage: false, kanFrem: true, henter: false }] }),
    })
    socket!.onclose!({ code: 1008 })

    expect(statusser).toEqual(['aaben', 'lukket'])
    expect(frames).toHaveLength(1)
    expect(faner).toHaveLength(1)

    strom.send({ t: 'nav', action: 'goto', url: 'example.dk' })
    expect(JSON.parse(sendt[0] ?? '')).toEqual({ t: 'nav', action: 'goto', url: 'example.dk' })
  })
})
