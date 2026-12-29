/** Live connections used by the Desk API facade. */
import type { ApiConfig, CentralFeedItem } from './api'
import { reportUnauthorized } from './authEvents'
import { UI_CATALOG_HEADER, UI_CATALOG_VERSION } from './uiKatalog'

const MAX_SSE_BUFFER = 2 * 1024 * 1024

/** SSE-live-feed af nerve-fyringer (ægte realtid). fetch-baseret (EventSource kan ikke
 *  sende Authorization). onItem pr. fyring. Returnér {abort}. */
export function streamCentral(
  config: ApiConfig,
  onItem: (item: CentralFeedItem) => void,
  onError?: () => void,
  onOpen?: () => void,
): { abort: () => void } {
  const ctrl = new AbortController()
  const run = async () => {
    const url = new URL('/central/stream', config.apiBaseUrl).toString()
    const headers: Record<string, string> = { Accept: 'text/event-stream' }
    if (config.authToken) headers.Authorization = `Bearer ${config.authToken}`
    let resp: Response
    try { resp = await fetch(url, { headers, signal: ctrl.signal }) } catch { onError?.(); return }
    if (!resp.ok || !resp.body) { onError?.(); return }
    if (ctrl.signal.aborted) return
    onOpen?.()
    const reader = resp.body.getReader()
    const dec = new TextDecoder()
    let buf = ''
    try {
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        for (let start = 0; start < value.byteLength; start += 65_536) {
          buf += dec.decode(value.subarray(start, start + 65_536), { stream: true })
          let i: number
          while ((i = buf.indexOf('\n\n')) !== -1) {
            if (i > MAX_SSE_BUFFER) { ctrl.abort(); throw new Error('SSE frame too large') }
            const block = buf.slice(0, i); buf = buf.slice(i + 2)
            for (const line of block.split('\n')) {
              if (line.startsWith('data:')) {
                try { onItem(JSON.parse(line.slice(5).trim()) as CentralFeedItem) } catch { /* skip */ }
              }
            }
          }
          if (buf.length > MAX_SSE_BUFFER) { ctrl.abort(); throw new Error('SSE frame too large') }
        }
      }
    } catch { /* aborted/network */ } finally {
      try { reader.releaseLock() } catch { /* noop */ }
      onError?.()
    }
  }
  void run()
  return { abort: () => ctrl.abort() }
}

export type FollowEndReason = 'terminal' | 'idle' | 'reconcile' | 'error'

export interface FollowRunControl {
  abort(): void
  getOffset(): number
  getRunId(): string | null
}

/** Passiv GET-follow med global frame-cursor. Starter aldrig et model-run. */
export function followRun(
  config: ApiConfig,
  sessionId: string,
  onEvent: (ev: import('./sseProtocol').StreamEvent) => void,
  onDone: (reason: FollowEndReason) => void,
  runId?: string | null,
  { fromIndex = 0, ended }: { fromIndex?: number; ended?: ReadonlySet<string> } = {},
): FollowRunControl {
  let ctrl: AbortController | null = null
  let aborted = false
  let generation = 0
  let offset = runId && Number.isSafeInteger(fromIndex) && fromIndex > 0 ? fromIndex : 0
  let currentRunId = runId ?? null
  let finished = false
  let attempt = 0

  const finish = (reason: FollowEndReason) => {
    if (finished || aborted) return
    finished = true
    onDone(reason)
  }
  const pause = (ms: number, myGeneration: number) => new Promise<boolean>((resolve) => {
    const timer = setTimeout(() => resolve(!aborted && generation === myGeneration), ms)
    if (aborted) { clearTimeout(timer); resolve(false) }
  })

  const run = async () => {
    while (!aborted && !finished) {
      const myGeneration = ++generation
      ctrl = new AbortController()
      const path = currentRunId
        ? `/chat/runs/${encodeURIComponent(currentRunId)}/subscribe?from_idx=${offset}`
        : `/chat/sessions/${encodeURIComponent(sessionId)}/live`
      const url = new URL(path, config.apiBaseUrl).toString()
      const headers: Record<string, string> = { Accept: 'text/event-stream', [UI_CATALOG_HEADER]: String(UI_CATALOG_VERSION) }
      if (config.authToken) headers.Authorization = `Bearer ${config.authToken}`
      let resp: Response
      try {
        resp = await fetch(url, { method: 'GET', headers, signal: ctrl.signal })
      } catch {
        if (aborted || generation !== myGeneration) return
        attempt += 1
        if (attempt > 6) { finish('error'); return }
        if (!await pause(Math.min(250 * 2 ** (attempt - 1), 5000), myGeneration)) return
        continue
      }
      if (aborted || generation !== myGeneration) return
      const responseRunId = resp.headers.get('x-run-id')
      if (currentRunId && responseRunId && currentRunId !== responseRunId) {
        ctrl.abort()
        finish('reconcile')
        return
      }
      if (responseRunId) currentRunId = responseRunId
      if (resp.status === 204) { finish('idle'); return }
      // Journalen kan registrere efterfølgeren lige før relæet binder
      // dens id. Prøv kun det bekræftede, endnu ulæste id i et kort vindue.
      if (ended?.size && offset === 0 && resp.status === 404 && attempt < 3) {
        ctrl.abort()
        if (!await pause(250 * 2 ** attempt++, myGeneration)) return
        continue
      }
      if (resp.status === 404 || resp.status === 410) { finish('reconcile'); return }
      if (resp.status === 401 || resp.status === 403) {
        if (resp.status === 401) reportUnauthorized()
        finish('error')
        return
      }
      if (resp.status === 503) {
        attempt += 1
        if (attempt > 6) { finish('error'); return }
        if (!await pause(Math.min(250 * 2 ** (attempt - 1), 5000), myGeneration)) return
        continue
      }
      if (!resp.ok || !resp.body) { finish('error'); return }

      const reader = resp.body.getReader()
      const dec = new TextDecoder()
      let buf = ''
      let sawStop = false
      try {
        for (;;) {
          const { value, done } = await reader.read()
          if (done) break
          if (aborted || generation !== myGeneration) return
          for (let start = 0; start < value.byteLength; start += 65_536) {
            buf += dec.decode(value.subarray(start, start + 65_536), { stream: true })
            let i: number
            while ((i = buf.indexOf('\n\n')) !== -1) {
              if (i > MAX_SSE_BUFFER) { ctrl.abort(); finish('error'); return }
              const block = buf.slice(0, i); buf = buf.slice(i + 2)
              if (!block.trim()) continue
              let data = ''
              for (const line of block.split('\n')) {
                if (line.startsWith('data:')) data += (data ? '\n' : '') + line.slice(5).trimStart()
              }
              if (!data) continue
              let event: import('./sseProtocol').StreamEvent
              try { event = JSON.parse(data) as import('./sseProtocol').StreamEvent } catch { continue }
              if (aborted || generation !== myGeneration) return
              // A stale relay must not turn a closed segment back into live work.
              if (ended?.size) {
                const incoming = event.type === 'message_start' ? event.message.id
                  : event.type === 'system_event' && event.kind === 'run' ? event.payload?.run_id : null
                if (typeof incoming === 'string' && ended.has(incoming)) {
                  ctrl.abort()
                  finish('reconcile')
                  return
                }
              }
              const before = offset
              if (event.type === 'system_event' && event.kind === 'relay_gap') {
                const raw = event as unknown as { resume_idx?: unknown; payload?: { resume_idx?: unknown } }
                const resume = Number(raw.resume_idx ?? raw.payload?.resume_idx)
                if (Number.isSafeInteger(resume) && resume >= offset) offset = resume
              } else if (event.type !== 'ping') {
                offset += 1
              }
              // Nyt autoritativt indhold beviser fremgang. Retry-loftet beskytter
              // mod en ubrudt fejlspiral, ikke mod mange adskilte netværksbrud i
              // et langt run.
              if (offset > before) attempt = 0
              onEvent(event)
              if (event.type === 'message_stop') {
                sawStop = true
                finish('terminal')
                break
              }
            }
            if (sawStop) break
            if (buf.length > MAX_SSE_BUFFER) { ctrl.abort(); finish('error'); return }
          }
          if (sawStop) break
        }
      } catch {
        if (aborted || generation !== myGeneration) return
      } finally {
        try { reader.releaseLock() } catch { /* noop */ }
      }
      if (sawStop || finished || aborted) return
      attempt += 1
      if (attempt > 6) { finish('error'); return }
      if (!await pause(Math.min(250 * 2 ** (attempt - 1), 5000), myGeneration)) return
    }
  }
  void run()
  return {
    abort: () => {
      if (aborted) return
      aborted = true
      generation += 1
      ctrl?.abort()
    },
    getOffset: () => offset,
    getRunId: () => currentRunId,
  }
}

/** Navnet paa den WS-subprotokol der baerer tokenet. Skal matche
 *  `core/runtime/ws_auth.SUBPROTOKOL` og web-UI'ens `WS_SUBPROTOKOL`. */
export const WS_SUBPROTOKOL = 'jarvis-bearer'

/**
 * Aabn event-socketen MED legitimation.
 *
 * `/ws` var uden auth indtil 15/9-2026 og streamede hele event-bussen —
 * indre stemme, raesonnements-konklusioner, private_brain — til enhver der
 * forbandt. Middlewaren er `app.middleware("http")`, saa WebSockets gik uden
 * om den helt.
 *
 * Tokenet gaar ad subprotokollen og ikke som `?token=`: uvicorns adgangslog
 * skriver hele stien med query, saa hver forbindelse ville laegge et gyldigt
 * token i journalen. Browsere kan ikke saette headers paa en WebSocket, men
 * de kan saette denne.
 *
 * Samlet ét sted fordi der er TRE kaldesteder i desk. Tre kopier ville drive
 * fra hinanden, og den ene der blev glemt ville fejle tavst — socketen falder
 * tilbage til polling, saa intet ser i stykker ud.
 */
export function openEventSocket(config: ApiConfig): WebSocket {
  const url = config.apiBaseUrl.replace(/^http/, 'ws').replace(/\/$/, '') + '/ws'
  const token = (config.authToken || '').trim()
  return token
    ? new WebSocket(url, [WS_SUBPROTOKOL, token])
    : new WebSocket(url)
}

