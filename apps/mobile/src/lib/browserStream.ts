/**
 * Mobil-klient til `/ws/browser` — den delte browser, samme kontrakt som PWA.
 *
 * Kontrakten findes allerede server-side (`apps/api/.../browser_stream.py`
 * + `core/browser/screencast.py`) og PWA'en bruger den
 * (`apps/jarvis-desk/src/lib/browserStream.ts`): JPEG-frames som binære
 * beskeder, faneliste som JSON, input som JSON den anden vej. Desk bruger
 * i stedet en ægte WebContentsView i Electron. Mobilen manglede kun
 * klienten — dette er den, med samme protokol og samme subprotokol-navn
 * (`jarvis-bearer`, tokenet i handshaket, aldrig i URL'en hvor
 * adgangsloggen ville skrive det).
 *
 * Owner-only håndhæves af serveren (lukker med 1008 `owner_required`).
 * Klienten lover derfor intet: en ikke-ejer ser en ærlig lukket-tilstand,
 * ikke en browser der lader som om den virker.
 */
import type { ApiConfig } from './types'

const SUBPROTOKOL = 'jarvis-bearer'

export interface StreamFane {
  tabsVersion?: number
  id: number
  url: string
  titel: string
  aktiv: boolean
  kanTilbage: boolean
  kanFrem: boolean
  henter: boolean
}

/** Præcis de beskeder `bygg_input` i screencast.py accepterer. */
export type StreamInput =
  | { t: 'mouse'; kind: 'move' | 'down' | 'up' | 'wheel'; x: number; y: number; button?: 'left' | 'middle' | 'right'; dx?: number; dy?: number }
  | { t: 'key'; kind: 'down' | 'up'; key: string }
  | { t: 'text'; text: string }
  | { t: 'resize'; w: number; h: number }
  | { t: 'nav'; tabsVersion?: number; action: 'back' | 'forward' | 'reload' | 'goto'; url?: string }
  | { t: 'tab'; tabsVersion?: number; action: 'new' | 'switch' | 'close'; index?: number; url?: string }

export type BrowserStatus = 'forbinder' | 'aaben' | 'lukket' | 'fejl'

export interface BrowserStream {
  send: (msg: StreamInput) => void
  close: () => void
}

export function browserStreamUrl(config: ApiConfig): string {
  return config.apiBaseUrl.replace(/^http/, 'ws').replace(/\/$/, '') + '/ws/browser'
}

/** Den del af WebSocket vi bruger — så en fake i test er lille (som broKlient). */
export interface BrowserSocket {
  send(data: string): void
  close(): void
  binaryType: string
  readyState: number
  onopen: (() => void) | null
  onclose: ((e: { code?: number; reason?: string }) => void) | null
  onerror: ((e: unknown) => void) | null
  onmessage: ((e: { data: unknown }) => void) | null
}

const WS_OPEN = 1

/** En frames pixelmål — det rum tryk skal oversættes til. */
export interface FrameMaal {
  width: number
  height: number
}

/** Den delte browsers viewport. Den er FÆLLES for alle klienter, så
 *  mobilen må ikke `resize` den ned til telefonens mål (det ville ændre
 *  siden for ejeren og alle andre) — den skal i stedet skalere tryk fra
 *  visningens mål til framens. 1280×720 er serverens mål, indtil en
 *  faktisk frame siger noget andet (se `jpegMaal`). */
export const STANDARD_FRAME_MAAL: FrameMaal = { width: 1280, height: 720 }

export function openBrowserStream(
  config: ApiConfig,
  handlers: {
    /** JPEG-frame som data:-URI, klar til <Image>, plus framens sande
     *  pixelmål — dem tryk skal skaleres til, ikke visningens. */
    onFrame: (uri: string, maal: FrameMaal) => void
    onTabs: (faner: StreamFane[]) => void
    onStatus: (status: BrowserStatus, lukkeKode?: number) => void
  },
  lavSocket: (url: string, protokoller?: string[]) => BrowserSocket = (url, protokoller) =>
    new WebSocket(url, protokoller) as unknown as BrowserSocket,
): BrowserStream {
  const token = (config.authToken || '').trim()
  const ws = lavSocket(
    browserStreamUrl(config),
    token ? [SUBPROTOKOL, token] : undefined,
  )
  // RN's WebSocket leverer binært som Blob eller ArrayBuffer afhængigt af
  // binaryType; arraybuffer er den form vi kan base64-kode synkront.
  ws.binaryType = 'arraybuffer'
  // En lukket socket må aldrig tale igen. Ved genforbindelse/config-skift
  // lukker panelet den gamle strøm og åbner en ny; den gamles sene
  // onclose/onmessage ville ellers overskrive den nyes status og frame
  // («lukket» oven på en levende forbindelse). Derfor afvises enhver
  // callback efter lukning — også en der allerede var fanget i en
  // variabel, da handlerne blev nulstillet.
  let lukket = false
  ws.onopen = () => {
    if (!lukket) handlers.onStatus('aaben')
  }
  ws.onclose = (e) => {
    if (lukket) return
    lukket = true
    handlers.onStatus('lukket', e?.code)
  }
  ws.onerror = () => {
    if (!lukket) handlers.onStatus('fejl')
  }
  ws.onmessage = (ev) => {
    if (lukket) return
    if (typeof ev.data === 'string') {
      try {
        const m = JSON.parse(ev.data) as { type?: string; tabs?: StreamFane[] }
        if (m.type === 'tabs' && Array.isArray(m.tabs)) handlers.onTabs(m.tabs)
      } catch {
        /* ukendt tekst ignoreres — fanelisten er kosmetisk */
      }
      return
    }
    const bytes = tilBytes(ev.data)
    if (bytes && bytes.length > 0) {
      handlers.onFrame(
        `data:image/jpeg;base64,${bytesTilBase64(bytes)}`,
        jpegMaal(bytes) ?? STANDARD_FRAME_MAAL,
      )
    }
  }
  return {
    send: (msg) => {
      if (!lukket && ws.readyState === WS_OPEN) ws.send(JSON.stringify(msg))
    },
    close: () => {
      if (lukket) return
      lukket = true
      ws.onopen = null
      ws.onclose = null
      ws.onerror = null
      ws.onmessage = null
      ws.close()
    },
  }
}

const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'

/** Bytes → base64 uden Buffer/btoa-afhængighed (Hermes har ingen af delene
 *  garanteret). Ren funktion, så den kan testes mod kendte vektorer. */
export function bytesTilBase64(bytes: Uint8Array): string {
  let ud = ''
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i] ?? 0
    const b = i + 1 < bytes.length ? (bytes[i + 1] ?? 0) : 0
    const c = i + 2 < bytes.length ? (bytes[i + 2] ?? 0) : 0
    ud += B64[a >> 2]
    ud += B64[((a & 3) << 4) | (b >> 4)]
    ud += i + 1 < bytes.length ? B64[((b & 15) << 2) | (c >> 6)] : '='
    ud += i + 2 < bytes.length ? B64[c & 63] : '='
  }
  return ud
}

function tilBytes(data: unknown): Uint8Array | null {
  if (data instanceof ArrayBuffer) return new Uint8Array(data)
  if (ArrayBuffer.isView(data)) {
    return new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
  }
  return null
}

/** Binær WS-besked → JPEG data:-URI, eller null hvis det ikke er bytes. */
export function frameTilDataUri(data: unknown): string | null {
  const bytes = tilBytes(data)
  if (!bytes || bytes.length === 0) return null
  return `data:image/jpeg;base64,${bytesTilBase64(bytes)}`
}

/** JPEG'ens pixelmål fra dens SOF-segment, eller null hvis de ikke kan læses.
 *
 *  Framens mål er grundlaget for tryk-skaleringen: serverens viewport er
 *  1280×720, uanset hvor lille telefonens visning er, så et tryk midt i en
 *  400×600-visning er (640, 360) i siden — ikke (200, 300). Målene læses
 *  af selve framen frem for at gættes, så en server med et andet mål
 *  stadig rammes rigtigt; kan de ikke læses, falder kalderen tilbage til
 *  STANDARD_FRAME_MAAL. */
export function jpegMaal(bytes: Uint8Array): FrameMaal | null {
  // SOI
  if (bytes.length < 4 || bytes[0] !== 0xff || bytes[1] !== 0xd8) return null
  let i = 2
  while (i + 1 < bytes.length) {
    // Segmenter starter med 0xFF (eventuelt gentaget som fyld) + markør.
    if (bytes[i] !== 0xff) return null
    let markoer = bytes[i + 1] ?? 0
    while (markoer === 0xff && i + 2 < bytes.length) {
      i += 1
      markoer = bytes[i + 1] ?? 0
    }
    // Selvstændige markører uden længde: SOI, EOI, TEM og RSTn.
    if (markoer === 0xd8 || markoer === 0xd9 || markoer === 0x01 ||
        (markoer >= 0xd0 && markoer <= 0xd7)) {
      i += 2
      continue
    }
    if (i + 3 >= bytes.length) return null
    const laengde = ((bytes[i + 2] ?? 0) << 8) | (bytes[i + 3] ?? 0)
    if (laengde < 2) return null
    // SOF0–SOF15 undtagen DHT (C4), JPG (C8) og DAC (CC): efter længden
    // kommer præcision (1 byte), højde og bredde som big-endian 16-bit.
    if (markoer >= 0xc0 && markoer <= 0xcf &&
        markoer !== 0xc4 && markoer !== 0xc8 && markoer !== 0xcc) {
      if (i + 8 >= bytes.length) return null
      const height = ((bytes[i + 5] ?? 0) << 8) | (bytes[i + 6] ?? 0)
      const width = ((bytes[i + 7] ?? 0) << 8) | (bytes[i + 8] ?? 0)
      return width > 0 && height > 0 ? { width, height } : null
    }
    // SOS: resten er billeddata, der er ingen SOF at finde bagefter.
    if (markoer === 0xda) return null
    i += 2 + laengde
  }
  return null
}

/** Tryk i visningen → koordinat i sidens viewport (frame-pixels).
 *  Samme regning som PWA'ens tilSideKoord, med visningens eget nulpunkt.
 *  `frame` er framens sande mål (1280×720), IKKE visningens: midten af en
 *  400×600-visning skal give (640, 360), ikke (200, 300). */
export function tilSideKoord(
  trykX: number,
  trykY: number,
  visning: { width: number; height: number },
  frame: { width: number; height: number },
): { x: number; y: number } {
  const x = visning.width > 0 ? (trykX / visning.width) * frame.width : 0
  const y = visning.height > 0 ? (trykY / visning.height) * frame.height : 0
  return {
    x: Math.min(Math.max(0, x), frame.width),
    y: Math.min(Math.max(0, y), frame.height),
  }
}

export function displayAddress(value: string) {
  const raw = value.trim()
  if (!raw || raw.length > 4096 || /\s/.test(raw)) return null
  if (raw === 'about:blank') return raw
  if (!/^https?:\/\//i.test(raw) && !/^[^:/?#]+\.[^:/?#]+(:\d+)?([/?#]|$)/.test(raw)) return null
  try {
    const url = new URL(/^https?:\/\//i.test(raw) ? raw : 'https://' + raw)
    return url.hostname && !url.username && !url.password ? url.toString() : null
  } catch { return null }
}

export function previewSize(space: FrameMaal, frame: FrameMaal, zoom: boolean) {
  const scale = Math.min(space.width / frame.width * (zoom ? 2 : 1), space.height / frame.height)
  return { width: frame.width * scale, height: frame.height * scale }
}
