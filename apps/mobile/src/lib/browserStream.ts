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
  | { t: 'nav'; action: 'back' | 'forward' | 'reload' | 'goto'; url?: string }
  | { t: 'tab'; action: 'new' | 'switch' | 'close'; index?: number; url?: string }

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

export function openBrowserStream(
  config: ApiConfig,
  handlers: {
    /** JPEG-frame som data:-URI, klar til <Image>. */
    onFrame: (uri: string) => void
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
  ws.onopen = () => handlers.onStatus('aaben')
  ws.onclose = (e) => handlers.onStatus('lukket', e?.code)
  ws.onerror = () => handlers.onStatus('fejl')
  ws.onmessage = (ev) => {
    if (typeof ev.data === 'string') {
      try {
        const m = JSON.parse(ev.data) as { type?: string; tabs?: StreamFane[] }
        if (m.type === 'tabs' && Array.isArray(m.tabs)) handlers.onTabs(m.tabs)
      } catch {
        /* ukendt tekst ignoreres — fanelisten er kosmetisk */
      }
      return
    }
    const uri = frameTilDataUri(ev.data)
    if (uri) handlers.onFrame(uri)
  }
  return {
    send: (msg) => {
      if (ws.readyState === WS_OPEN) ws.send(JSON.stringify(msg))
    },
    close: () => ws.close(),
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

/** Binær WS-besked → JPEG data:-URI, eller null hvis det ikke er bytes. */
export function frameTilDataUri(data: unknown): string | null {
  let bytes: Uint8Array | null = null
  if (data instanceof ArrayBuffer) bytes = new Uint8Array(data)
  else if (ArrayBuffer.isView(data)) {
    bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
  }
  if (!bytes || bytes.length === 0) return null
  return `data:image/jpeg;base64,${bytesTilBase64(bytes)}`
}

/** Tryk i visningen → koordinat i sidens viewport (frame-pixels).
 *  Samme regning som PWA'ens tilSideKoord, med visningens eget nulpunkt. */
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
