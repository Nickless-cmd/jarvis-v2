import {
  displayAddress, previewSize,
  browserStreamUrl,
  bytesTilBase64,
  frameTilDataUri,
  jpegMaal,
  openBrowserStream,
  STANDARD_FRAME_MAAL,
  tilSideKoord,
  type BrowserSocket,
  type FrameMaal,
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

  it('midten af en 1280x720-frame i en 400x600-visning er (640, 360)', () => {
    // Serverens viewport er fælles og krympes ikke til telefonen; panelet
    // skal skalere tryk op til framens mål, ikke sende visningens.
    expect(tilSideKoord(200, 300, { width: 400, height: 600 }, STANDARD_FRAME_MAAL)).toEqual({
      x: 640,
      y: 360,
    })
    expect(STANDARD_FRAME_MAAL).toEqual({ width: 1280, height: 720 })
  })
})

/** Minimal JPEG: SOI, et APP0-segment der skal springes over, SOF0 med mål. */
function jpegMedMaal(width: number, height: number): Uint8Array {
  return new Uint8Array([
    0xff, 0xd8, // SOI
    0xff, 0xe0, 0x00, 0x04, 0x00, 0x00, // APP0, længde 4
    0xff, 0xc0, 0x00, 0x0b, 0x08, // SOF0, længde 11, præcision 8
    (height >> 8) & 0xff, height & 0xff,
    (width >> 8) & 0xff, width & 0xff,
    0x01, 0x01, 0x11, 0x00, // 1 komponent
    0xff, 0xd9, // EOI
  ])
}

describe('jpegMaal', () => {
  it('læser framens sande mål fra SOF-segmentet', () => {
    expect(jpegMaal(jpegMedMaal(1280, 720))).toEqual({ width: 1280, height: 720 })
    expect(jpegMaal(jpegMedMaal(800, 600))).toEqual({ width: 800, height: 600 })
  })

  it('ikke-JPEG og afkortet JPEG giver null (fallback til standardmål)', () => {
    expect(jpegMaal(new Uint8Array([1, 2, 3]))).toBeNull()
    expect(jpegMaal(new Uint8Array([0xff, 0xd8, 0xff]))).toBeNull()
    expect(jpegMaal(jpegMedMaal(1280, 720).slice(0, 8))).toBeNull()
  })
})

describe('openBrowserStream', () => {
  it('token i subprotokol, frames og faner skilles, input sendes som JSON', () => {
    let socket: BrowserSocket | null = null
    let url = ''
    let protokoller: string[] | undefined
    const sendt: string[] = []
    const frames: string[] = []
    const frameMaal: FrameMaal[] = []
    const faner: unknown[] = []
    const statusser: string[] = []

    const strom = openBrowserStream(
      config,
      {
        onFrame: (uri, maal) => {
          frames.push(uri)
          frameMaal.push(maal)
        },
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
    socket!.onmessage!({ data: jpegMedMaal(1280, 720).buffer })
    socket!.onmessage!({
      data: JSON.stringify({ type: 'tabs', tabs: [{ id: 0, url: 'https://x.dk', titel: 'X', aktiv: true, kanTilbage: false, kanFrem: true, henter: false }] }),
    })

    strom.send({ t: 'nav', action: 'goto', url: 'example.dk' })
    expect(JSON.parse(sendt[0] ?? '')).toEqual({ t: 'nav', action: 'goto', url: 'example.dk' })

    socket!.onclose!({ code: 1008 })

    expect(statusser).toEqual(['aaben', 'lukket'])
    expect(frames).toHaveLength(1)
    // Framens mål følger med, så panelet kan skalere tryk til 1280x720.
    expect(frameMaal).toEqual([{ width: 1280, height: 720 }])
    expect(faner).toHaveLength(1)
  })

  it('callbacks fra en lukket (gammel) socket afvises', () => {
    const sockets: BrowserSocket[] = []
    const lavSocket = (): BrowserSocket => {
      const s: BrowserSocket = {
        send: () => {},
        close: () => {},
        binaryType: '',
        readyState: 1,
        onopen: null,
        onclose: null,
        onerror: null,
        onmessage: null,
      }
      sockets.push(s)
      return s
    }
    const haendelser: string[] = []
    const handlers = {
      onFrame: () => haendelser.push('frame'),
      onTabs: () => haendelser.push('faner'),
      onStatus: (s: string) => haendelser.push(s),
    }

    const gammel = openBrowserStream(config, handlers, lavSocket)
    const gammelSocket = sockets[0]!
    // Fang handlerne, som en allerede køet callback ville have dem, før
    // panelet lukker den gamle strøm og åbner en ny (genforbindelse).
    const senOpen = gammelSocket.onopen!
    const senMessage = gammelSocket.onmessage!
    const senClose = gammelSocket.onclose!
    const senError = gammelSocket.onerror!
    gammel.close()

    const ny = openBrowserStream(config, handlers, lavSocket)
    sockets[1]!.onopen!()
    expect(haendelser).toEqual(['aaben'])

    // Den gamle sockets sene callbacks må ikke overskrive den nyes
    // tilstand med «lukket»/«fejl» eller en forældet frame/faneliste.
    senOpen()
    senMessage({ data: jpegMedMaal(1280, 720).buffer })
    senMessage({ data: JSON.stringify({ type: 'tabs', tabs: [] }) })
    senError(new Error('gammel'))
    senClose({ code: 1006 })
    expect(haendelser).toEqual(['aaben'])

    // Og der sendes ikke på en lukket strøm.
    const sendt: string[] = []
    gammelSocket.send = (d) => sendt.push(d)
    gammel.send({ t: 'nav', action: 'reload' })
    expect(sendt).toEqual([])

    ny.close()
    ny.close() // idempotent
  })

  it('server-lukning leveres én gang; senere fejl/frames afvises', () => {
    let socket: BrowserSocket | null = null
    const haendelser: string[] = []
    openBrowserStream(
      config,
      {
        onFrame: () => haendelser.push('frame'),
        onTabs: () => haendelser.push('faner'),
        onStatus: (s, kode) => haendelser.push(kode ? `${s}:${kode}` : s),
      },
      () => {
        socket = {
          send: () => {},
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
    socket!.onopen!()
    socket!.onclose!({ code: 1008 })
    socket!.onerror!(new Error('sen'))
    socket!.onmessage!({ data: jpegMedMaal(1280, 720).buffer })
    socket!.onclose!({ code: 1006 })
    expect(haendelser).toEqual(['aaben', 'lukket:1008'])
  })
})

it('viser delt browser uden forvrængning og begrænser zoom til ledig højde', () => {
  const frame = { width: 1280, height: 720 }
  const screen = { width: 400, height: 600 }
  expect(previewSize(screen, frame, false)).toEqual({width: 400, height: 225})
  expect(previewSize(screen, frame, true)).toEqual({width: 800, height: 450})
  expect(previewSize({ ...screen, height: 180 }, frame, true)).toEqual({width: 320, height: 180})
})

it('accepterer webadresser og afviser ukendte protokoller før afsendelse', () => {
  expect(displayAddress(' example.org/a ')).toBe('https://example.org/a')
  expect(displayAddress('http://localhost:3000')).toBe('http://localhost:3000/')
  for (const value of ['file:///private', 'javascript:alert(1)', 'example.com@evil.com', 'tekst uden adresse']) {
    expect(displayAddress(value)).toBeNull()
  }
})
