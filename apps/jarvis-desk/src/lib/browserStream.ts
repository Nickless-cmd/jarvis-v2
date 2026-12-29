import { validActivity, type Activity } from '../../electron/browserActivity'
/**
 * Klient til `/ws/browser` — Jarvis' server-side browser som JPEG-frames.
 *
 * Bruges af JarvisBrowserPanel når Electron-broen (`window.jarvisDesk.browser`)
 * mangler, dvs. i PWA/web. Egen fil, så den delte `api.ts` er urørt; subprotokol-
 * navnet er det samme som `WS_SUBPROTOKOL` og `core/runtime/ws_auth.SUBPROTOKOL`.
 */
import type { ApiConfig } from './tokenRenewal'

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

export type StreamInput =
  | { t: 'mouse'; kind: 'move' | 'down' | 'up' | 'wheel'; x: number; y: number; button?: 'left' | 'middle' | 'right'; dx?: number; dy?: number }
  | { t: 'key'; kind: 'down' | 'up'; key: string }
  | { t: 'text'; text: string }
  | { t: 'resize'; w: number; h: number }
  | { t: 'nav'; action: 'back' | 'forward' | 'reload' | 'goto'; url?: string }
  | { t: 'tab'; action: 'new' | 'switch' | 'close'; index?: number; url?: string }

export type BrowserControl = { mode: 'agent' | 'user' | 'stopped'; version: string; canStop?: boolean }
export type ControlAction = 'take' | 'release' | 'stop'

export type TextTarget = Pick<StreamFane, 'id' | 'url'> & { version: string }

export interface BrowserStream {
  control: (action: ControlAction, version: string) => boolean
  send: (msg: StreamInput, target?: TextTarget) => void
  close: () => void
}

export function browserStreamUrl(config: ApiConfig): string {
  return config.apiBaseUrl.replace(/^http/, 'ws').replace(/\/$/, '') + '/ws/browser'
}

export function openBrowserStream(
  config: ApiConfig,
  handlers: {
    onActivity?: (event: Activity) => void
    onControl: (state: BrowserControl) => void
    onFrame: (jpeg: Blob) => void
    onTabs: (faner: StreamFane[]) => void
    onStatus: (status: 'open' | 'closed' | 'error') => void
  },
): BrowserStream {
  const url = browserStreamUrl(config)
  const token = (config.authToken || '').trim()
  const ws = token ? new WebSocket(url, [SUBPROTOKOL, token]) : new WebSocket(url)
  let state: BrowserControl | undefined
  let active: StreamFane | undefined
  let closed = false
  ws.binaryType = 'blob'
  ws.onopen = () => handlers.onStatus('open')
  ws.onclose = () => { closed = true; handlers.onStatus('closed') }
  ws.onerror = () => handlers.onStatus('error')
  ws.onmessage = (ev: MessageEvent) => {
    if (closed) return
    if (typeof ev.data === 'string') {
      try {
        const m = JSON.parse(ev.data) as Partial<BrowserControl & Activity> & { type?: string; tabs?: StreamFane[] }
        if (m.type === 'control' && (m.mode === 'user' || m.mode === 'agent' || m.mode === 'stopped') &&
            typeof m.version === 'string' && m.version) {
          state = { mode: m.mode, version: m.version }
          if (m.canStop === true) state.canStop = true
          handlers.onControl(state)
        }
        if (m.type === 'activity' && state?.mode === 'agent' && state.version === m.version && validActivity(m)) {
          handlers.onActivity?.(m)
          return
        }
        if (m.type === 'tabs' && Array.isArray(m.tabs)) {
          active = m.tabs.find(tab => tab.aktiv)
          handlers.onTabs(m.tabs)
        }
      } catch { /* ignorér ukendt tekst */ }
    } else if (ev.data instanceof Blob) {
      handlers.onFrame(ev.data)
    }
  }
  return {
    control: (action, version) => {
      if (closed || ws.readyState !== WebSocket.OPEN || state?.version !== version) return false
      state = undefined
      ws.send(JSON.stringify({ t: 'control', action, version }))
      return true
    },
    send: (msg, target) => {
      // A newer WS event may already have arrived before React dismisses the keyboard.
      if (target && (target.version !== state?.version || target.id !== active?.id || target.url !== active.url)) return
      if (!closed && state?.mode === 'user' && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ ...msg, version: state.version }))
      }
    },
    close: () => { closed = true; ws.close() },
  }
}

/** Musekoordinat i canvas -> koordinat i sidens viewport (frame-pixels). */
export function tilSideKoord(
  clientX: number, clientY: number, rect: { left: number; top: number; width: number; height: number },
  frameW: number, frameH: number,
): { x: number; y: number } {
  const x = rect.width > 0 ? ((clientX - rect.left) / rect.width) * frameW : 0
  const y = rect.height > 0 ? ((clientY - rect.top) / rect.height) * frameH : 0
  return { x: Math.max(0, x), y: Math.max(0, y) }
}

const MUSEKNAP: Record<number, 'left' | 'middle' | 'right'> = { 0: 'left', 1: 'middle', 2: 'right' }
export const museKnap = (b: number): 'left' | 'middle' | 'right' => MUSEKNAP[b] ?? 'left'
