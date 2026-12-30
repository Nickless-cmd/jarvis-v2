/**
 * jarvis-desk stream client — robust SSE-konsument af /chat/stream/v2.
 *
 * Design-mål:
 *   1. Konsumerer Anthropic-style protokol (message_start → content_block_*
 *      → message_stop) som specificeret i
 *      docs/superpowers/specs/2026-06-10-chat-stream-v2-design.md
 *
 *   2. ROBUSTHED på samme niveau som Claude Code:
 *      - Auto-reconnect med exponential backoff (1s → 2s → 4s → 8s → 15s → 30s)
 *      - Last-event-id resume (når server understøtter det)
 *      - Heartbeat detection: hvis vi ikke ser ping i 70s → forbindelsen død
 *      - AbortController support til ren cancellation
 *      - Auto-reset reconnectAttempt når én besked lykkes
 *
 *   3. TYPED ERRORS — aldrig generisk "Something went wrong":
 *      - NetworkError: TCP/DNS/connectivity
 *      - AuthError: 401/403 — auth-token udløbet
 *      - RateLimitError: 429 — backoff request
 *      - ServerError: 5xx — server crashed
 *      - ProtocolError: malformed SSE / unexpected event
 *      - StreamCancelled: bevidst abort fra klient
 *      Hver error indeholder context (URL, status code, retry-able boolean)
 *
 *   4. SIKKERHED:
 *      - Bearer token i Authorization header (ALDRIG i URL)
 *      - Validér event-types før dispatch (forhindrer prototype pollution)
 *      - Strict JSON-parsing med size limits
 *      - Ingen eval / Function()
 */

import { UI_CATALOG_VERSION, UI_CATALOG_HEADER } from './uiKatalog'

// ─── Typed event-modellen (Anthropic-style v2) ────────────────────────
// Udtrukket til sseProtocol.ts (delt med rich-rendering). Re-eksporteres her
// for bagudkompatibilitet med eksisterende imports.

/** UI-katalogversion denne klient forstår (serverens `ui_catalog_version.SUPPORTED`). */
export { UI_CATALOG_VERSION }

export type {
  MessageStartEvent,
  ContentBlockStartEvent,
  ContentBlockDeltaEvent,
  ContentBlockStopEvent,
  MessageDeltaEvent,
  MessageStopEvent,
  PingEvent,
  SystemEvent,
  StreamEvent,
} from './sseProtocol'

import type { TurnTiming } from './turnTiming'
import type { StreamEvent } from './sseProtocol'
import { optag } from './streamCapture'

// ─── Typed errors ──────────────────────────────────────────────────────

export type ErrorCategory =
  | 'network'
  | 'auth'
  /** 403 MED en forklaring fra serveren — fx enheds-reglen (19/9-2026).
   *  Tokenet er fint; det er handlingen der ikke er tilladt her. */
  | 'forbidden'
  /** 5xx MED en forklaring fra serveren (8/10-2026). Serveren er oppe og
   *  svarede bevidst nej — fx «medlemschat er sat på pause». Skal behandles
   *  som en afvisning, ikke som en forbigående serverfejl: den må ikke
   *  genforsøges, og den ægte besked skal frem i stedet for «Forbindelse
   *  afbrudt». */
  | 'refused'
  | 'rate_limit'
  | 'server'
  | 'protocol'
  | 'cancelled'
  | 'unknown'

export class StreamError extends Error {
  category: ErrorCategory
  retryable: boolean
  statusCode: number | null
  context: Record<string, unknown>
  /** Canonical ErrorKind (fx "network.timeout"). Additivt — legacy call-sites sætter den ikke. */
  kind?: string
  /** Hvor fejlen opstod: 'client' (denne stream-klient) eller 'stream' (backend-envelope). */
  origin: 'client' | 'stream'

  constructor(
    category: ErrorCategory,
    message: string,
    options: {
      retryable?: boolean
      statusCode?: number | null
      context?: Record<string, unknown>
      cause?: Error
      kind?: string
      origin?: 'client' | 'stream'
    } = {},
  ) {
    super(message)
    this.name = 'StreamError'
    this.category = category
    this.retryable = options.retryable ?? false
    this.statusCode = options.statusCode ?? null
    this.context = options.context ?? {}
    this.kind = options.kind
    this.origin = options.origin ?? 'client'
    if (options.cause) (this as Error & { cause?: Error }).cause = options.cause
  }

  /** Bedste-gæt canonical kind fra category, hvis ingen eksplicit kind. */
  canonicalKind(): string {
    if (this.kind) return this.kind
    switch (this.category) {
      case 'network': return 'network.unreachable'
      case 'auth': return 'auth.token_expired'
      case 'forbidden': return 'auth.forbidden'
      case 'refused': return 'server.refused'
      case 'rate_limit': return 'model.rate_limited'
      case 'server': return 'server.error'
      case 'protocol': return 'protocol.malformed'
      case 'cancelled': return 'ui.stream_disconnect'
      default: return 'ui.unknown'
    }
  }

  /** Bruger-venlig dansk besked. Sikker at vise i UI. */
  userMessage(): string {
    switch (this.category) {
      case 'network':
        return 'Kunne ikke forbinde til Jarvis. Tjek netværk eller server-adresse.'
      case 'auth':
        return 'Adgangstoken er udløbet eller ugyldig. Log ind igen.'
      case 'forbidden':
      case 'refused':
        return this.message
      case 'rate_limit':
        return 'For mange forespørgsler. Prøver igen om lidt.'
      case 'server':
        return 'Jarvis-server svarede med en fejl. Vi prøver igen automatisk.'
      case 'protocol':
        return 'Modtaget uventet data fra serveren. Forbindelsen genstartes.'
      case 'cancelled':
        return 'Forespørgsel afbrudt.'
      case 'unknown':
      default:
        return `Uventet fejl: ${this.message}`
    }
  }
}

/**
 * Læs serverens egen forklaring ud af et fejlsvar.
 *
 * FastAPI lægger den i `detail`. Målt 8/10-2026: 503-blokaden på /chat/stream
 * bar beskeden «Medlemschat er midlertidigt sat på pause…», men klienten læste
 * den kun ved 403 — ved 5xx blev den kastet væk og erstattet af «Server-fejl
 * HTTP 503», som UI'et derefter gjorde til «Forbindelse afbrudt».
 *
 * Returnerer '' når kroppen ikke er JSON med en tekstlig detail (fx en proxys
 * HTML-side) — så gælder den generiske fejl uændret.
 */
async function laesDetail(response: Response): Promise<string> {
  return response
    .text()
    .then((t) => {
      try {
        const d = (JSON.parse(t) as { detail?: unknown }).detail
        return typeof d === 'string' ? d.trim() : ''
      } catch {
        return ''
      }
    })
    .catch(() => '')
}

// ─── Reconnect backoff schedule ─────────────────────────────────────────

const RECONNECT_BACKOFF_MS = [1000, 2000, 4000, 8000, 15000, 30000]
const PING_TIMEOUT_MS = 90_000 // R2: 90s uden event → hung (synlig prompt, ikke abort)
const MAX_BODY_BYTES = 50 * 1024 * 1024 // 50MB hard cap på enkelt-event payload

// ─── Hovedklassen ──────────────────────────────────────────────────────

export interface SelectedSurface {
  run_id: string
  surface_id: string
  revision: number
}

export interface StreamRequest {
  timing?: TurnTiming
  apiBaseUrl: string
  authToken: string | null
  sessionId: string
  message: string
  selectedSurface?: SelectedSurface
  approvalMode?: 'ask' | 'trust'
  thinkingMode?: 'think' | 'fast' | 'deep'
  attachmentIds?: string[]
  /** @-nævnte filer som struktureret reference (serveren resolver `path`). */
  fileRefs?: Array<{ path: string; rel: string }>
  /** Projekt sessionen er bundet til. */
  projectId?: string | null
  /** UI-mode → backend tool-scope. 'chat' begrænser til samtale-værktøjer.
   *  Default 'chat' (appen er chat-only pt.; cowork/code sender egen mode). */
  mode?: 'chat' | 'cowork' | 'code'
  /** Code-mode workspace (hvor Jarvis' fil-tools arbejder). */
  workspaceKind?: 'container' | 'workstation'
  workspaceRoot?: string
  /** Konkret model-id + provider-valg (rolle-bevidst routing). */
  model?: string
  providerChoice?: string
  /** Server-authoritative Plan mode; valid only together with mode='code'. */
  planMode?: boolean
  /** R1: default false for chat-lane. Blind auto-reconnect re-POSTer beskeden →
   *  duplikerer user-message + nyt run. Kun true hvis serveren understøtter
   *  ægte resume (fremtidig). */
  autoReconnect?: boolean
}

export interface StreamHandlers {
  /** Hvert v2-event leveres her, typet. */
  onEvent: (event: StreamEvent) => void
  /** Private, connection-local offer; consumers must validate before use. */
  onRenderOffer?: (offer: unknown) => void
  /** Serverens handshake-svar: 'cards' = understoettet, 'text' = fallback til ren tekst. */
  onCatalogHandshake?: (svar: { mode: 'cards' | 'text'; supported: number[] }) => void
  /** R3: aktivt run_id fra message_start — bruges til server-cancel. */
  onRunId?: (runId: string) => void
  /** R2: watchdog 90s uden event — UI viser HangPrompt (genoptag/afbryd). */
  onHung?: () => void
  /** R1: stream brudt og autoReconnect=false — bevar partial, vis "genoptag". */
  onInterrupted?: () => void
  /** Genforbinder til et koerende run fra vandmaerket (fase 10). Tallet er
   *  forsoeg nr. N — UI kan vise «genforbinder» i stedet for «afbrudt». */
  onReconnecting?: (attempt: number) => void
  /** Endelig fejl (efter alle retries opbrugt eller non-retryable). */
  onError?: (error: StreamError) => void
  /** Strømmen er endegyldigt færdig (message_stop set eller abort). */
  onComplete?: () => void
}

/** Kontrol-håndtag returneret af startStream. */
export interface StreamControl {
  /** Luk forbindelsen lokalt (netværks-abort). Server-cancel håndteres af
   *  caller via api.cancelRun(getRunId()). */
  abort: () => void
  /** Aktivt run_id fra message_start, eller null hvis endnu ukendt. */
  getRunId: () => string | null
  getOffset?: () => number
}

/**
 * Send en besked og konsumér /chat/stream/v2.
 *
 * Returnerer et StreamControl-håndtag (abort + getRunId).
 */
/** Et kendt run beholdes under udfald. Ventetiden er begrænset, ikke runnets levetid. */
const MAX_RESUME_DELAY_MS = 30_000

/**
 * Vandmaerket efter en modtaget ramme.
 *
 * Foer talte hver ramme, ogsaa `ping`. Men pings logges aldrig i run_event_log
 * (de smides vaek som keepalive), og baade den live stroem og subscribe sender
 * deres egne hvert 5. sekund i stilhed. Hver ping skubbede vandmaerket ét
 * skridt forbi serverens indeks, saa en genoptagelse efter N pings SPRANG N
 * AEGTE rammer over — en `content_block_start` (hele blokken vaek) eller
 * `message_stop` (turen haenger). Tavst; efter en genstart er alt der, fordi den
 * henter fra databasen (16/9-2026).
 *
 * Gap-markoeren er heller ikke en log-ramme; den baerer serverens position for
 * rammerne efter den (`resume_idx`). Samme regel som mobilens `naesteOffset`.
 */
export function naesteVandmaerke(
  set: number,
  ramme: { type?: string; kind?: string; resume_idx?: unknown },
): number {
  if (ramme.type === 'ping' || ramme.type === 'flade_ack_offer') return set
  if (ramme.type === 'system_event' && ramme.kind === 'relay_gap') {
    const idx = ramme.resume_idx
    return typeof idx === 'number' && Number.isFinite(idx) ? idx : set
  }
  return set + 1
}

export function startStream(
  request: StreamRequest,
  handlers: StreamHandlers,
): StreamControl {
  const abortController = new AbortController()
  let activeRunId: string | null = null
  let reconnectAttempt = 0
  let lastEventId: string | null = null
  /** Antal modtagne frames — vandmaerket vi genoptager fra. */
  let framesSeen = 0
  /** Saettes naar vi skal genforbinde til et koerende run i stedet for at
   *  starte forfra. `null` = foerste forbindelse (POST). */
  let resumeRunId: string | null = null
  /** Genoptagelser uden fremgang. Nulstilles naar en frame lander. */
  let genoptagForsoeg = 0
  let userAborted = false
  let pingWatchdogTimer: ReturnType<typeof setTimeout> | null = null

  const log = (msg: string, ctx?: Record<string, unknown>): void => {
    // Console-log for udvikler. Ingen sensitive data — token er nedklassificeret.
    // eslint-disable-next-line no-console
    console.log(`[streamClient] ${msg}`, ctx ?? '')
  }

  const resetPingWatchdog = (): void => {
    if (pingWatchdogTimer) clearTimeout(pingWatchdogTimer)
    pingWatchdogTimer = setTimeout(() => {
      // R2: 90s uden event → signalér 'hung' til UI (synlig prompt), IKKE
      // abort. Brugeren beslutter genoptag/afbryd. Tavs reconnect ville
      // kunne duplikere user-message (R1).
      log('ping watchdog: no event in 90s — signalling hung')
      handlers.onHung?.()
    }, PING_TIMEOUT_MS)
  }

  const stopPingWatchdog = (): void => {
    if (pingWatchdogTimer) {
      clearTimeout(pingWatchdogTimer)
      pingWatchdogTimer = null
    }
  }

  const dispatchEvent = (eventName: string, dataStr: string, receivedAt: number): void => {
    // Rå optagelse FØR alt andet — også før size-cap'en og JSON-parsingen, så
    // en droppet eller defekt ramme også havner i filen. Det er præcis de
    // rammer der ikke naar frem, der kan forklare hvad Bjoern ser.
    // Kaster aldrig; slaaet fra er den ét boolsk tjek.
    if (eventName !== 'flade_ack_offer') optag(eventName, dataStr)
    // SIKKERHED: cap event-size så en ondsindet eller buggy server ikke
    // kan crashe os via en gigantisk payload.
    if (dataStr.length > MAX_BODY_BYTES) {
      log('event payload exceeds MAX_BODY_BYTES — dropping', {
        size: dataStr.length,
      })
      return
    }

    let parsed: unknown
    try {
      parsed = JSON.parse(dataStr)
    } catch (e) {
      throw new StreamError(
        'protocol',
        `Malformed JSON in event ${eventName}`,
        {
          retryable: false,
          context: eventName === 'flade_ack_offer' ? { event: eventName }
            : { event: eventName, snippet: dataStr.slice(0, 200) },
          cause: eventName === 'flade_ack_offer' ? undefined : e instanceof Error ? e : undefined,
        },
      )
    }

    if (typeof parsed !== 'object' || parsed === null) {
      throw new StreamError('protocol', `Event ${eventName} payload is not an object`, {
        retryable: false,
        context: { event: eventName },
      })
    }

    const payload = parsed as { type?: string }
    if (typeof payload.type !== 'string') {
      throw new StreamError('protocol', `Event ${eventName} payload missing 'type' field`, {
        retryable: false,
        context: eventName === 'flade_ack_offer' ? { event: eventName } : { event: eventName, payload },
      })
    }

    // A connection offer is never replayed or sent through the ordinary event
    // pipeline, which may retain/log its payload. The capability is evidence
    // only after the receiving consumer validates its scope and revision.
    if (eventName === 'flade_ack_offer') {
      if (payload.type === 'flade_ack_offer') {
        try { handlers.onRenderOffer?.(parsed) } catch { /* private offer is unknown on consumer failure */ }
      }
      resetPingWatchdog()
      return
    }

    // Validér at event-name og payload.type matcher (forhindrer
    // forkert-routede beskeder fra en buggy server).
    if (eventName !== payload.type) {
      log('event name vs payload.type mismatch — dispatching by payload.type', {
        eventName,
        type: payload.type,
      })
    }

    // Reset ping watchdog ved ENHVER aktivitet, ikke kun ping.
    resetPingWatchdog()

    // Vandmaerke: tallet `/chat/runs/{id}/subscribe?from_idx=` genoptager fra.
    // Kun rammer der LIGGER i serverens run-log taeller — se naesteVandmaerke.
    framesSeen = naesteVandmaerke(framesSeen, parsed as { type?: string; kind?: string })
    genoptagForsoeg = 0                 // fremgang: lange runs maa gerne genoptage mange gange

    // R3: fang aktivt run_id så caller kan server-cancel. Serveren sender det
    // tomt i message_start; det rigtige run_id kommer i system_event kind=run.
    if (payload.type === 'message_start') {
      const id = (parsed as { message?: { id?: string } }).message?.id
      // 'skipped' er et sentinel, ikke et run (se sse_v2_events.SystemEvent):
      // det må ikke blive til et aktivt run, en resume-adresse eller et
      // cancel-mål. Et skip har ingen run-log at genoptage fra.
      if (id && id !== 'skipped') { activeRunId = id; handlers.onRunId?.(id) }
    } else if (payload.type === 'system_event') {
      const se = parsed as { kind?: string; payload?: { run_id?: string } }
      if (se.kind === 'run' && se.payload?.run_id) {
        activeRunId = se.payload.run_id
        handlers.onRunId?.(se.payload.run_id)
      }
    }

    // Dispatch til klient. Vi tager nu (efter validering) det validerede
    // payload som StreamEvent — TypeScript-bro er bevidst.
    handlers.onEvent(parsed as StreamEvent)
    if (request.timing) {
      try { request.timing.event(parsed as StreamEvent, receivedAt) } catch { request.timing.close() }
    }
  }

  const parseSseStream = async (response: Response): Promise<void> => {
    if (!response.body) {
      throw new StreamError('protocol', 'Response has no body', { retryable: true })
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    try {
      while (true) {
        // A body read can fail after fetch() already succeeded. It is still
        // a transport failure, not a fatal unknown error or proof of completion.
        let next: ReadableStreamReadResult<Uint8Array>
        try {
          next = await reader.read()
        } catch (cause) {
          if (abortController.signal.aborted) throw cause
          throw new StreamError('network', 'Forbindelsen til streamen blev afbrudt', {
            retryable: true, cause: cause instanceof Error ? cause : undefined,
          })
        }
        const { value, done } = next
        if (done) break
        const receivedAt = request.timing ? performance.now() : 0
        buffer += decoder.decode(value, { stream: true })

        // SSE event-format: \n\n adskiller events.
        let dblNewlineIdx
        while ((dblNewlineIdx = buffer.indexOf('\n\n')) !== -1) {
          const block = buffer.slice(0, dblNewlineIdx)
          buffer = buffer.slice(dblNewlineIdx + 2)

          if (!block.trim()) continue

          // Parse SSE block — kan have flere felter (event:, data:, id:, retry:)
          let eventName = 'message'
          let data = ''
          let id: string | null = null

          for (const line of block.split('\n')) {
            if (line.startsWith('event:')) {
              eventName = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              data += (data ? '\n' : '') + line.slice(5).trimStart()
            } else if (line.startsWith('id:')) {
              id = line.slice(3).trim()
            } else if (line.startsWith(':')) {
              // SSE comment — typisk keepalive. Reset watchdog.
              resetPingWatchdog()
            }
          }

          if (id) lastEventId = id

          if (data) {
            dispatchEvent(eventName, data, receivedAt)

            // message_stop = endelig færdig. Vi forlader reconnect-loopet.
            if (eventName === 'message_stop') {
              userAborted = true // ikke en bruger-abort, men vi vil ikke reconnecte
              stopPingWatchdog() // ellers fyrer 90s-watchdog onHung EFTER færdig svar
              handlers.onComplete?.()
              return
            }
          }
        }
      }
    } finally {
      reader.releaseLock()
    }
  }

  const connectOnce = async (): Promise<void> => {
    // GENOPTAGELSE (fase 10). Kender vi run_id'et, genforbinder vi med et GET
    // paa serverens run-log fra vores vandmaerke — ikke en re-POST.
    //
    // Kommentaren dér hvor klienten foer gav op sagde det rigtige: «blind
    // re-POST ville duplikere user-message + lave nyt run». Det er praecis
    // fase 10's krav om at et gen-forsoeg ALDRIG maa gentage en mutation.
    // Men den eneste genforbindelse desk kendte VAR re-POST, saa den stoppede
    // i stedet for at bruge den vej mobil-klienten allerede har bevist.
    // `subscribe` er en ren laesning: intet nyt run, ingen dubletter.
    const genoptager = resumeRunId !== null
    const url = genoptager
      ? new URL(
          `/chat/runs/${encodeURIComponent(resumeRunId as string)}/subscribe`
          + `?from_idx=${framesSeen}`,
          request.apiBaseUrl,
        ).toString()
      : new URL('/chat/stream/v2', request.apiBaseUrl).toString()
    log('connecting', { url, attempt: reconnectAttempt + 1, genoptager,
                        fromIdx: framesSeen })

    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'Cache-Control': 'no-cache',
      // Handshake: hvilken UI-katalogversion denne klient kan rendere. Ukendt
      // version → serveren leverer ren tekst i stedet for kort (scenarie 90).
      [UI_CATALOG_HEADER]: String(UI_CATALOG_VERSION),
    }
    if (request.authToken) {
      headers.Authorization = `Bearer ${request.authToken}`
      if (handlers.onRenderOffer) headers['X-Jarvis-Render-Ack'] = 'v1'
    }
    if (lastEventId) {
      headers['Last-Event-ID'] = lastEventId
    }

    let response: Response
    try {
      const body = genoptager ? undefined : JSON.stringify({
        ...(request.timing ? { trace_id: request.timing.id } : {}),
        session_id: request.sessionId,
        message: request.message,
        selected_surface: request.selectedSurface,
        attachment_ids: request.attachmentIds ?? [],
        file_refs: request.fileRefs ?? [],
        project_id: request.projectId ?? null,
        approval_mode: request.approvalMode ?? 'ask',
        // Hvilken flade beskeden kommer fra. Serveren bruger den til at
        // sende et godkendelses-kort tilbage til DEN skærm han sidder ved,
        // i stedet for til en vilkårlig registreret telefon (20/9-2026).
        surface: 'desk',
        thinking_mode: request.thinkingMode ?? 'think',
        mode: request.mode ?? 'chat',
        workspace_kind: request.workspaceKind ?? '',
        workspace_root: request.workspaceRoot ?? '',
        model: request.model ?? '',
        provider_choice: request.providerChoice ?? '',
        plan_mode: request.planMode ?? false,
      })
      if (!genoptager) request.timing?.post()
      response = genoptager
        ? await fetch(url, {
            method: 'GET',
            headers: { Accept: 'text/event-stream', 'Cache-Control': 'no-cache',
                       [UI_CATALOG_HEADER]: String(UI_CATALOG_VERSION),
                       ...(request.authToken
                           ? { Authorization: `Bearer ${request.authToken}` }
                           : {}) },
            signal: abortController.signal,
          })
        : await fetch(url, {
        method: 'POST',
        headers,
        body,
        signal: abortController.signal,
      })
    } catch (e) {
      // fetch() afviste — typisk netværk eller abort.
      if (abortController.signal.aborted) {
        throw new StreamError('cancelled', 'Stream aborted by client', {
          retryable: false,
        })
      }
      throw new StreamError(
        'network',
        `Kunne ikke nå serveren: ${(e as Error).message}`,
        {
          retryable: true,
          context: { url },
          cause: e instanceof Error ? e : undefined,
        },
      )
    }

    if (response.ok) {
      const mode = response.headers.get('X-Jarvis-UI-Catalog-Mode')
      if (mode === 'cards' || mode === 'text') {
        const supported = (response.headers.get('X-Jarvis-UI-Catalog-Supported') ?? '')
          .split(',').map((v) => Number(v)).filter((v) => Number.isInteger(v) && v > 0)
        try { handlers.onCatalogHandshake?.({ mode, supported }) } catch { /* handshake er kun informativ */ }
      }
    }
    // HTTP status-klassificering.
    // En manglende eller ryddet stream siger ikke, om runnet er færdigt.
    // Gå gennem den eksisterende session-reattach/reconcile før UI'et afsluttes.
    if (genoptager && (response.status === 404 || response.status === 410)) {
      userAborted = true
      stopPingWatchdog()
      handlers.onInterrupted?.()
      return
    }
    // En 403 MED en forklaring er et nej til handlingen, ikke et udløbet token
    // (fx «Code mode kræver at denne enhed er tilføjet i desk»). Før blev enhver
    // 403 til «log ind igen» — forkert besked, og den sendte folk den forkerte vej.
    if (response.status === 403) {
      const forklaring = await laesDetail(response)
      // The Code policy message mentions the token issued after pairing.
      // That is not an expired login and a retry will only duplicate the turn.
      if (/^Code mode kræver at denne enhed er tilføjet i desk/i.test(forklaring) && /\btoken\b/i.test(forklaring)) {
        const guidance = typeof window !== 'undefined' && 'jarvisDesk' in window
          ? 'Åbn Indstillinger → Konto → Enheder, og vælg Tilføj denne computer. Brug din totrinskode, også hvis computeren allerede står på listen.'
          : 'Åbn Code igen, og godkend browseren fra en tilføjet Jarvis Desk under Indstillinger → Konto → Enheder.'
        throw new StreamError('forbidden', 'Denne enhed mangler godkendelse til Code. ' + guidance, {
          retryable: false, statusCode: 403,
        })
      }
      if (forklaring && !/token|udløbet|expired/i.test(forklaring)) {
        throw new StreamError('forbidden', forklaring, { retryable: false, statusCode: 403 })
      }
    }
    if (response.status === 401 || response.status === 403) {
      throw new StreamError('auth', `HTTP ${response.status}`, {
        retryable: false,
        statusCode: response.status,
      })
    }
    if (!genoptager && response.status === 409) {
      const detail = await laesDetail(response)
      const message = new Map([
        ['previous_turn_busy', 'Beskeden blev ikke sendt. Vent på det igangværende svar, og prøv igen.'],
        ['message_not_delivered', 'Beskeden er gemt, men nåede ikke den aktive tur. Send den igen, når turen er færdig.'],
        ['duplicate_turn_pending', 'Den samme besked er allerede under behandling. Vent på svaret.'],
      ]).get(detail)
      if (message) throw new StreamError('refused', message, { retryable: false, statusCode: 409 })
    }
    if (response.status === 429) {
      // Brug Retry-After hvis givet.
      const retryAfter = response.headers.get('Retry-After')
      throw new StreamError('rate_limit', `Rate-limited (HTTP 429)`, {
        retryable: true,
        statusCode: 429,
        context: { retryAfter },
      })
    }
    if (response.status >= 500) {
      // Serveren svarer MED en forklaring → det er en bevidst afvisning, ikke
      // en forbigående fejl. Ikke-retryable betyder at fejlen går til onError
      // og viser den ÆGTE besked. Før gik en retryable 503 i stedet til
      // onInterrupted — på en frisk POST findes intet run_id at genoptage på —
      // og brugeren fik «Forbindelse afbrudt» for en besked der lå lige for.
      const forklaring = await laesDetail(response)
      if (forklaring && !genoptager) {
        throw new StreamError('refused', forklaring, {
          retryable: false,
          statusCode: response.status,
        })
      }
      throw new StreamError('server', `Server-fejl HTTP ${response.status}`, {
        retryable: true,
        statusCode: response.status,
      })
    }
    if (!response.ok) {
      throw new StreamError('unknown', `Uventet HTTP ${response.status}`, {
        retryable: false,
        statusCode: response.status,
      })
    }

    // Start ping-watchdog. Server skal sende ping hvert 5s.
    resetPingWatchdog()

    // Parse stream — kaster på protokolfejl.
    await parseSseStream(response)

    // message_stop set parseSseStream userAborted=true og kaldte onComplete →
    // vi er endegyldigt færdige; kast IKKE (ellers udløses falsk "interrupted").
    if (userAborted) return

    // Hvis vi når herhen uden message_stop, var det en uventet ende.
    // (Stream lukkede uden afslutningsbesked.)
    throw new StreamError('network', 'Stream sluttede uden message_stop', {
      retryable: true,
    })
  }

  const runReconnectLoop = async (): Promise<void> => {
    while (!userAborted) {
      try {
        await connectOnce()
        // connectOnce returnerede uden at kaste → message_stop er set → færdig.
        return
      } catch (e) {
        stopPingWatchdog()
        if (userAborted || abortController.signal.aborted) {
          // Bruger aborted midt i strømmen (reader.read() kaster AbortError i Chromium) — exit clean.
          handlers.onComplete?.()
          return
        }
        const err =
          e instanceof StreamError
            ? e
            : new StreamError('unknown', (e as Error).message, {
                cause: e as Error,
              })

        if (err.category === 'cancelled') {
          // Bruger aborted — exit clean.
          handlers.onComplete?.()
          return
        }

        if (!err.retryable) {
          // Fatal — giv klienten besked og stop.
          handlers.onError?.(err)
          return
        }

        // GENOPTAG I STEDET FOR AT GIVE OP (fase 10).
        //
        // Her stod foer: «blind re-POST ville duplikere user-message + lave
        // nyt run» — og saa `onInterrupted`. Praemissen var rigtig og
        // konklusionen for haard: re-POST er ikke den eneste genforbindelse.
        // Serveren har en run-log, og `subscribe` er en REN LAESNING fra et
        // vandmaerke. Intet nyt run, ingen dubletter. Mobil-klienten har brugt
        // den vej hele tiden; desk kendte den bare ikke.
        //
        // Uden run_id er der intet at genoptage — da gaelder den gamle regel.
        if (activeRunId) {
          genoptagForsoeg += 1
          resumeRunId = activeRunId
          handlers.onReconnecting?.(genoptagForsoeg)
          const ventMs = Math.min(MAX_RESUME_DELAY_MS, 500 * 2 ** Math.min(genoptagForsoeg - 1, 6))
          await new Promise((r) => setTimeout(r, ventMs))
          continue
        }

        if (!request.autoReconnect) {
          handlers.onInterrupted?.()
          return
        }

        if (reconnectAttempt >= RECONNECT_BACKOFF_MS.length * 2) {
          // Vi har prøvet rigtig mange gange. Giv op for at undgå
          // uendelig spinning.
          handlers.onError?.(
            new StreamError(
              err.category,
              `Opgav efter ${reconnectAttempt} forsøg: ${err.message}`,
              { retryable: false, context: { lastError: err } },
            ),
          )
          return
        }

        // autoReconnect=true (fremtidig resume-lane): backoff og prøv igen.
        const delayMs =
          RECONNECT_BACKOFF_MS[
            Math.min(reconnectAttempt, RECONNECT_BACKOFF_MS.length - 1)
          ] ?? 30000
        reconnectAttempt++

        await new Promise((resolve) => setTimeout(resolve, delayMs))
      }
    }
  }

  // Start hele loopet i baggrunden.
  void runReconnectLoop()

  // Returnér kontrol-håndtag: lokal abort + run_id-getter (R3).
  return {
    abort: () => {
      userAborted = true
      stopPingWatchdog()
      abortController.abort()
    },
    getRunId: () => activeRunId,
    getOffset: () => framesSeen,
  }
}
