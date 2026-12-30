import { createContext } from 'react'
import type { ApiConfig } from './apiTypes'
import type { StreamEvent } from './sseProtocol'

declare const __BUILD_ID__: string
declare const __WEB_BUILD__: boolean

type Mode = 'chat' | 'code'
type Marker = { trace_id?: unknown; run_id?: unknown; client_linked?: unknown; attempt?: unknown; block?: unknown; seq?: unknown }
const ordinal = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
type Flag = 'hidden' | 'offscreen' | 'reconnect' | 'replay' | 'interrupted' | 'no_text' | 'unmatched'
export const TimingContext = createContext<TurnTiming | null>(null)

// One ephemeral ticket travels with the queued item. Never serialize it with the message.
export type TimingTicket = (config: ApiConfig, session: string, mode: string, turn: string) => TurnTiming | null

export function startTiming(config: ApiConfig, session: string, mode: Mode, start: number, scope: AbortSignal): TimingTicket {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  const id = 'tt_' + btoa(String.fromCharCode(...bytes)).slice(0, 22).replaceAll('+', '-').replaceAll('/', '_')
  let used = false
  let hidden = document.visibilityState !== 'visible'
  const hide = () => { if (document.visibilityState !== 'visible') hidden = true }
  document.addEventListener('visibilitychange', hide, { signal: scope })
  const expire = setTimeout(() => document.removeEventListener('visibilitychange', hide), 300_000)
  const cancel = () => clearTimeout(expire)
  scope.addEventListener('abort', cancel, { once: true })
  return (current, sid, lane, turn) => {
    document.removeEventListener('visibilitychange', hide)
    clearTimeout(expire)
    scope.removeEventListener('abort', cancel)
    if (used) return null
    used = true
    if (!turn || scope.aborted || session !== sid || lane !== mode ||
        config.apiBaseUrl !== current.apiBaseUrl || !config.authToken || config.authToken !== current.authToken ||
        performance.now() - start > 300_000) return null
    return new TurnTiming(id, body => postTiming(current, body), session, mode, start, turn, scope, hidden)
  }
}

export class TurnTiming {
  private postMs?: number
  private run = ''
  private block?: number
  private matched?: { attempt: number; block: number; seq: number }
  private offset = 0
  private end = 0
  private received?: number
  private processed?: number
  private commit?: number
  private closed = false
  private flags = new Set<Flag>()
  private deadline: ReturnType<typeof setTimeout>
  private visibility = () => { if (document.visibilityState !== 'visible') this.flags.add('hidden') }
  private leave = () => this.close()

  constructor(readonly id: string, private send: (body: object) => void, private session: string, private mode: Mode, private start: number,
              private turn: string, private scope: AbortSignal, hidden: boolean) {
    if (hidden) this.flags.add('hidden')
    this.visibility()
    document.addEventListener('visibilitychange', this.visibility)
    scope.addEventListener('abort', this.leave)
    this.deadline = setTimeout(() => this.finish('interrupted'), 300_000)
  }

  // Only the explicit receipt below may leave the client.
  toJSON() { return undefined }

  private elapsed() { return Math.round(performance.now() - this.start) }

  post() {
    if (this.closed || this.postMs !== undefined) return
    this.postMs = this.elapsed()
  }

  // receivedAt belongs to reader.read() completing the frame, including a split SSE terminator.
  // processed is dispatch to the frame queue. DOM commit includes the reducer and pacing.
  event(e: StreamEvent, receivedAt: number) {
    if (this.closed) return
    const marker = (e as { jarvis_tt?: Marker }).jarvis_tt
    if (e.type === 'message_start') {
      if (this.run) return this.finish('replay')
      if ((e.message.session_id && e.message.session_id !== this.session) || e.message.origin ||
          marker?.trace_id !== this.id || marker.client_linked !== true ||
          typeof marker.run_id !== 'string' || !marker.run_id || marker.run_id.length > 200) return this.close()
      this.run = marker.run_id
    }
    if (!this.run) return
    if (e.type === 'content_block_start' && e.content_block.type === 'text') {
      if (e.index === this.block) return this.finish('replay')
      if (this.matched) return
      if (e.content_block.text?.trim()) return this.finish('unmatched')
      this.block = e.index
      this.offset = e.content_block.text?.length ?? 0
    }
    if (e.type !== 'content_block_delta' || e.delta.type !== 'text_delta') return
    if (this.matched) {
      if (marker && marker.attempt === this.matched.attempt) this.finish('replay')
      return
    }
    if (e.index !== this.block || typeof e.delta.text !== 'string') return this.finish('unmatched')
    if (!e.delta.text.trim()) {
      this.offset += e.delta.text.length
      return
    }
    if (marker?.trace_id !== this.id || marker.block !== this.block || !ordinal(marker.block) ||
        !ordinal(marker.attempt) || !ordinal(marker.seq)) return this.finish('unmatched')
    this.matched = { attempt: marker.attempt, block: marker.block, seq: marker.seq }
    this.end = this.offset + e.delta.text.length
    this.received = Math.round(receivedAt - this.start)
    this.processed = this.elapsed()
  }

  complete() {
    if (this.closed) return
    if (this.received === undefined) return this.finish('no_text')
    // The last network frame may precede the first paced glyph.
    clearTimeout(this.deadline)
    this.deadline = setTimeout(() => this.finish('unmatched'), 30_000)
  }

  owns(turn: string, index: number) {
    return this.turn === turn && this.block === index
  }

  matches(turn: string, index: number, offset: number) {
    return !this.closed && this.received !== undefined && this.owns(turn, index)
      && offset >= this.offset && offset < this.end
  }

  mounted(root: HTMLElement) {
    if (this.closed || this.commit !== undefined) return
    this.commit = this.elapsed()
    // Two frame boundaries give one paint opportunity. Never call this physical display time.
    requestAnimationFrame(() => {
      if (this.closed) return
      if (!visibleGlyph(root)) return this.finish('offscreen')
      requestAnimationFrame(() => {
        if (this.closed) return
        if (!visibleGlyph(root)) return this.finish('offscreen')
        this.finish(undefined, this.elapsed())
      })
    })
  }

  close() {
    this.closed = true
    clearTimeout(this.deadline)
    document.removeEventListener('visibilitychange', this.visibility)
    this.scope.removeEventListener('abort', this.leave)
  }

  finish(flag?: Flag, paint?: number) {
    if (this.closed) return
    this.close()
    if (!this.run || this.postMs === undefined) return
    this.visibility()
    if (flag) this.flags.add(flag)
    const body = {
      trace_id: this.id, session_id: this.session, run_id: this.run,
      client: {
        type: typeof __WEB_BUILD__ !== 'undefined' && __WEB_BUILD__ ? 'pwa' : 'desk',
        build: typeof __BUILD_ID__ === 'string' ? __BUILD_ID__ : 'test',
        mode: this.mode,
      },
      matched: this.matched ?? null,
      marks_ms: { c1: this.postMs, c2: this.received ?? null, processed: this.processed ?? null,
        commit: this.commit ?? null, c3: this.flags.size ? null : paint ?? null },
      flags: { hidden: this.flags.has('hidden'), reconnect: this.flags.has('reconnect'), replay: this.flags.has('replay'),
        out_of_view: this.flags.has('offscreen'), late: this.flags.has('interrupted') ||
          this.flags.has('unmatched') },
    }
    this.send(body)
  }
}

async function postTiming(config: ApiConfig, body: object) {
  try {
    await fetch(new URL('/chat/turn-timeline/client', config.apiBaseUrl).toString(), {
      method: 'POST', cache: 'no-store', redirect: 'error',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + config.authToken },
      body: JSON.stringify(body),
    })
  } catch { /* Lost measurement. Never retry a submission. */ }
}

function visibleGlyph(root: HTMLElement): boolean {
  if (!root.isConnected || document.visibilityState !== 'visible') return false
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const start = node.nodeValue?.search(/\S/) ?? -1
    if (start < 0) continue
    const parent = node.parentElement
    if (!parent || !parent.checkVisibility?.({ opacityProperty: true, visibilityProperty: true })) return false
    const range = document.createRange()
    range.setStart(node, start)
    range.setEnd(node, start + 1)
    const r = range.getBoundingClientRect()
    if (!r.width || !r.height) return false
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
    return !!top && (parent.contains(top) || (root.contains(top) && top.contains(parent)))
  }
  return false
}
