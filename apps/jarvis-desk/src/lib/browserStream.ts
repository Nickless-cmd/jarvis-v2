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
  tabsVersion?: number
}

export type StreamInput =
  | { t: 'mouse'; kind: 'move' | 'down' | 'up' | 'wheel'; x: number; y: number; button?: 'left' | 'middle' | 'right'; dx?: number; dy?: number }
  | { t: 'key'; kind: 'down' | 'up'; key: string }
  | { t: 'text'; text: string }
  | { t: 'resize'; w: number; h: number }
  | { t: 'nav'; tabsVersion?: number; action: 'back' | 'forward' | 'reload' | 'goto'; url?: string }
  | { t: 'tab'; tabsVersion?: number; action: 'new' | 'switch' | 'close'; index?: number; url?: string }

export type BrowserControl = { mode: 'agent' | 'user' | 'stopped'; version: string; canStop?: boolean; fieldInput?: boolean }
export type ControlAction = 'take' | 'release' | 'stop'

export type TextTarget = Pick<StreamFane, 'id' | 'url'> & { version: string }

export type FieldReply = 'ready' | 'inserted' | 'invalid' | 'unknown'
export interface FieldEdit {
  insert: (text: string) => void
  close: () => void
}

export interface BrowserStream {
  touchContext: (version: string, tab?: number, url?: string) => symbol | undefined
  selectField: (target: TextTarget, receive: (reply: FieldReply) => void) => FieldEdit
  control: (action: ControlAction, version: string) => boolean
  send: (msg: StreamInput) => void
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
  // React may batch a tab change and a pointer-up in the same render.
  // Keep the gesture tied to the uninterrupted view, even on A → B → A.
  let touchContext = Symbol()
  let closed = false
  let nextRequest = 0
  let edit: { request: number; version: string; receive: (reply: FieldReply) => void } | undefined
  ws.binaryType = 'blob'
  ws.onopen = () => handlers.onStatus('open')
  ws.onclose = () => { closed = true; handlers.onStatus('closed') }
  ws.onerror = () => handlers.onStatus('error')
  ws.onmessage = (ev: MessageEvent) => {
    if (closed) return
    if (typeof ev.data === 'string') {
      try {
        const m = JSON.parse(ev.data) as Partial<BrowserControl & Activity> & { type?: string; tabs?: StreamFane[] }
        if (m.type === 'field') {
          const { request, status } = m as { request?: unknown; status?: unknown }
          if (edit && request === edit.request && edit.version === m.version && m.version === state?.version &&
              (status === 'ready' || status === 'invalid' || status === 'inserted' || status === 'unknown')) {
            edit.receive(status)
          }
          return
        }
        if (m.type === 'control' && (m.mode === 'user' || m.mode === 'agent' || m.mode === 'stopped') &&
            typeof m.version === 'string' && m.version) {
          if (state?.version !== m.version || state.mode !== m.mode) touchContext = Symbol()
          state = { mode: m.mode, version: m.version }
          if (m.canStop === true) state.canStop = true
          if (m.fieldInput === true) state.fieldInput = true
          handlers.onControl(state)
        }
        if (m.type === 'activity' && state?.mode === 'agent' && state.version === m.version && validActivity(m)) {
          handlers.onActivity?.(m)
          return
        }
        if (m.type === 'tabs' && Array.isArray(m.tabs)) {
          const next = m.tabs.find(tab => tab.aktiv)
          if (next?.id !== active?.id || next?.url !== active?.url) touchContext = Symbol()
          active = next
          handlers.onTabs(m.tabs)
        }
      } catch { /* ignorér ukendt tekst */ }
    } else if (ev.data instanceof Blob) {
      handlers.onFrame(ev.data)
    }
  }
  return {
    touchContext: (version, tab, url) =>
      !closed && state?.mode === 'user' && state.version === version && active?.id === tab && active?.url === url
        ? touchContext : undefined,
    control: (action, version) => {
      if (closed || ws.readyState !== WebSocket.OPEN || state?.version !== version) return false
      state = undefined
      ws.send(JSON.stringify({ t: 'control', action, version }))
      return true
    },
    selectField: (target, receive) => {
      const request = ++nextRequest
      const { version } = target
      const send = (action: 'select' | 'insert' | 'cancel', text?: string) => {
        if (closed || ws.readyState !== WebSocket.OPEN || state?.mode !== 'user' ||
            !state.fieldInput || version !== state.version || request !== edit?.request ||
            active?.id !== target.id || active.url !== target.url) return false
        ws.send(JSON.stringify({ t: 'field', action, request, version, text }))
        return true
      }
      let phase: 'select' | 'ready' | 'insert' | 'done' = 'select'
      edit = { request, version, receive: status => {
        if (phase === 'done' || (status === 'ready' && phase !== 'select') ||
            (status === 'inserted' && phase !== 'insert')) return
        phase = status === 'ready' ? 'ready' : 'done'
        receive(status)
      } }
      if (!send('select')) edit.receive('invalid')
      return {
        insert: text => {
          if (phase !== 'ready') return
          phase = 'insert'
          if (!send('insert', text)) receive('invalid')
        },
        close: () => {
          if (edit?.request !== request) return
          if (phase === 'select' || phase === 'ready') send('cancel')
          edit = undefined
        },
      }
    },
    send: msg => {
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
