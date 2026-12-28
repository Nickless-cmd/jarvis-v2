import { UI_CATALOG_HEADER, UI_CATALOG_VERSION } from './uiKatalog'
import EventSource from 'react-native-sse'
import { noterEvent } from './streamTempo'

import type { ApiConfig } from './types'
import { renderAckHeaders, type StreamEvent } from './sseProtocol'
import { RenderAckCoordinator, hentRenderAck, saetRenderAck } from './renderAck'

export interface StreamRequest {
  config: ApiConfig
  sessionId: string
  message: string
  approvalMode?: 'ask' | 'trust'
  thinkingMode?: 'think' | 'fast' | 'deep'
  mode?: 'chat' | 'cowork' | 'code'
  model?: string
  providerChoice?: string
  researchMode?: boolean
  attachmentIds?: string[]
  /** Stabil idempotens-noegle fra offline-koeen (postens id). Serveren
   *  deduper paa den, saa en retry efter tabt kvittering ikke sender to gange. */
  clientMessageId?: string
  /** Genoptag et run der allerede kører, i stedet for at sende en ny besked.
   *
   *  Appen river strømmen ned MED VILJE når den baggrunder (Android dræber
   *  SSE alligevel), men runnet kører videre server-side. Den indbyggede
   *  reconnect nedenfor dækker kun den UTILSIGTEDE død: `abort()` sætter
   *  `closed = true`, så den gren springes over. Uden denne vej var der
   *  ingen måde tilbage til et kørende run — man måtte lukke appen helt.
   */
  genoptag?: { runId: string; fromIdx: number }
}

export interface DedupReceipt {
  version: 1
  sessionId: string
  clientMessageId: string
  messageId: string
  runId: string
  state: string
  outcome: string
}

export interface StreamHandlers {
  onEvent: (event: StreamEvent) => void
  onRunId?: (runId: string) => void
  /** Verificeret dedup-replay-kvittering. Fyrer KUN naar serverens
   *  kvittering matcher denne foresporgsels session + client_message_id og
   *  baerer det originale besked-id. Er aldrig et aktivt run. */
  onDedupReceipt?: (receipt: DedupReceipt) => void
  onReconnecting?: (attempt: number) => void
  onInterrupted?: () => void
  onError?: (error: Error) => void
  onComplete?: () => void
  onReconcile?: (reason: 'unknown' | 'pruned') => void
  /** Render-ack-tilbud (`flade_ack_offer`). Sættes handleren (og findes
   *  et token), sendes `X-Jarvis-Render-Ack: v1` på alle strømveje.
   *  Tilbuddet er privat for forbindelsen, ligger IKKE i run-loggen og går
   *  ALDRIG gennem onEvent/reduceren. */
  onRenderOffer?: (offer: unknown) => void
}

/**
 * Render-ACK-koordinatoren for én strøm.
 *
 * Den instantieres HER, fordi det er det eneste sted der ser alle tre
 * hændelser dens kontrakt bygger på: tilbuddet (`flade_ack_offer` på
 * netop denne forbindelse), run-id'et (`bindRun`) og genforbindelsen
 * (`reconnect()` ugyldiggør den døde forbindelses tilbud). Før blev den
 * aldrig oprettet, så headeren blev aldrig annonceret, serveren udstedte
 * ingen tilbud, og `NativeRichBlock`s kvittering var et tavst hul.
 *
 * Jarvis' main-kæde opretter allerede en tur-koordinator i
 * `renderAckStore` FØR `startStream` (den registrerer sig som aktiv).
 * Den genbruges her i stedet for at oprette en parallel kopi: ellers fik
 * begge instanser samme tilbud, og hver sin kvitteringsvej kunne sende
 * samme nonce. Genbrug kræver samme session, at den stadig er aktiv
 * (ikke terminal/lukket) og at et kendt genoptag-run ikke strider mod
 * dens binding. Ellers oprettes en ny, som overtager den globale plads
 * komponenterne kvitterer gennem; en afløst koordinator røres ikke —
 * dens egne handlere afslutter den, og dens tilbud hører til dens egen
 * forbindelse.
 *
 * Uden handler, session eller token er der ingen identitet at binde til
 * og ingen kvittering at sende, så der oprettes ingen koordinator her.
 * Headeren følger handler + token (main-kædens kontrakt): en kalder kan
 * kende sessionen uden at give den til strømmen (`genoptagKoerende`
 * sender `sessionId: ''`, men handleren binder til ejer-sessionen), og
 * så skal tilbuddet stadig kunne nå handleren. Uden token kan ingen
 * kvittere, så da annonceres headeren ikke: en evne man ikke har, må
 * ikke loves væk.
 */
function nyRenderAck(
  config: ApiConfig,
  sessionId: string,
  runId = '',
  harHandler = false,
): RenderAckCoordinator | null {
  if (!sessionId || !config.authToken || !harHandler) return null
  const eksisterende = hentRenderAck()
  if (eksisterende?.turnId && eksisterende.erAktiv
    && eksisterende.sessionId === sessionId
    && (!runId || !eksisterende.bundetRunId || eksisterende.bundetRunId === runId)) {
    if (runId) eksisterende.bindRun(runId)
    return eksisterende
  }
  const koordinator = new RenderAckCoordinator(config, sessionId, undefined, runId)
  saetRenderAck(koordinator)
  return koordinator
}

/**
 * Strømmen er væk for alvor (abort før terminal). Den globale plads
 * ryddes, så næste samtale ikke kvitterer gennem en død koordinator, og
 * ventende tilbud fra den afbrudte forbindelse ugyldiggøres med det
 * samme (`close`, ikke `finish`: forbindelsen blev revet ned med vilje,
 * og et genoptag får en ny koordinator med nye tilbud).
 *
 * Efter terminal er det omvendt: `finish()` lader tilbuddet leve mens
 * teksten pacés ud, så en flade der monterer sent stadig kan kvittere —
 * derfor bliver den også stående på den globale plads i nådetiden. Den
 * næste strøm overtager pladsen, og indtil da beskytter identitetens
 * session/run mod at en anden samtales flade kvitterer gennem den.
 */
function lukRenderAck(koordinator: RenderAckCoordinator | null, efterTerminal: boolean): void {
  if (!koordinator) return
  if (efterTerminal) {
    koordinator.finish()
    return
  }
  if (hentRenderAck() === koordinator) saetRenderAck(null)
  koordinator.close()
}

export function errorDetail(event: unknown): string {
  const e = event as {
    type?: string
    message?: string
    xhrStatus?: number
    xhrState?: number
    error?: { message?: string }
  }
  // En 403 MED en forklaring er et nej til handlingen, ikke et udløbet token —
  // fx «Code mode kræver at denne enhed er tilføjet i desk» (19/9-2026). Så er
  // forklaringen hele beskeden.
  if (e.xhrStatus === 403 && e.message) {
    try {
      const d = (JSON.parse(e.message) as { detail?: unknown }).detail
      if (typeof d === 'string' && d) return d
    } catch { /* ikke JSON — falder igennem */ }
  }
  const parts: string[] = []
  if (e.type) parts.push(e.type)
  if (typeof e.xhrStatus === 'number') parts.push(`http=${e.xhrStatus}`)
  if (typeof e.xhrState === 'number') parts.push(`state=${e.xhrState}`)
  if (e.message) parts.push(e.message)
  if (e.error?.message) parts.push(e.error.message)
  return parts.length ? parts.join(' · ') : 'ukendt'
}

export interface StreamControl {
  abort: () => void
  getRunId: () => string | null
  /** Hvor mange frames vi har modtaget. Skal gemmes FØR `abort()`, ellers
   *  forsvinder det med closuren — og så kan et run kun genoptages fra 0,
   *  hvilket ville afspille hele turen igen. */
  getOffset: () => number
}

/**
 * Genoptagelses-maerket efter en modtaget ramme.
 *
 * Kun rammer der LIGGER i serverens run-log taeller. Foer talte hver ramme,
 * ogsaa `ping` — men pings logges aldrig (run_event_log smider dem vaek som
 * keepalive), og baade den live stroem og subscribe sender deres egne hvert 5.
 * sekund i stilhed. Hver ping skubbede maerket ét skridt forbi serverens
 * indeks, saa en genoptagelse efter N pings SPRANG N AEGTE rammer over: en
 * `content_block_start` (hele tekstblokken vaek) eller `message_stop` (turen
 * haenger paa «arbejder»). Tavst — alt er der efter en genstart, fordi den
 * henter fra databasen (16/9-2026).
 *
 * Gap-markoeren er heller ikke en log-ramme. Den baerer i stedet serverens
 * position for rammerne efter den (`resume_idx`).
 */
export function naesteOffset(offset: number, ramme: { type?: string; kind?: string; payload?: unknown }): number {
  if (ramme.type === 'ping' || ramme.type === 'flade_ack_offer') return offset
  if (ramme.type === 'system_event' && ramme.kind === 'relay_gap') {
    const r = (ramme as { resume_idx?: unknown; payload?: { resume_idx?: unknown } })
    const idx = typeof r.resume_idx === 'number' ? r.resume_idx : r.payload?.resume_idx
    return typeof idx === 'number' && Number.isFinite(idx) ? idx : offset
  }
  return offset + 1
}

const eventNames = [
  'message_start',
  'content_block_start',
  'content_block_delta',
  'content_block_stop',
  'message_delta',
  'message_stop',
  'ping',
  'system_event',
  // §4.1 round-niveau-retry: serveren emitter disse som EGNE SSE-event-navne
  // (event: retry / event: round_restart_discard_partial). De skal registreres
  // her, ellers leverer react-native-sse dem aldrig til reduceren. Desk modtager
  // dem allerede (manuel SSE-reader). `retry` tolereres no-op; discard rydder den
  // live on-screen partial (advisory — serveren har allerede trunkeret det
  // persisterede svar, så en klient der ignorerer det forbliver korrekt).
  'retry',
  'round_restart_discard_partial',
  // Runde-etiketten. Uden navnet her leverer `react-native-sse` den ALDRIG —
  // samme fælde som `retry` og `round_restart_discard_partial` ovenfor, hvor
  // desk fik dem og mobilen ikke.
  'tool_round_label',
  // Privat render-tilbud til DENNE forbindelse: kun leveret hvis
  // forespørgslen bærer `X-Jarvis-Render-Ack: v1`. Uden navnet leverer
  // react-native-sse det aldrig. Tæller ikke i offset (ikke en
  // run-log-ramme) og går ikke gennem onEvent.
  'flade_ack_offer'
] as const

type StreamEventName = (typeof eventNames)[number]
type SsePayloadEvent = { data?: string | null; message?: string | null }

const MAX_RECONNECTS = 5
// Serveren sender ping cirka hvert 5. sekund, også mens et værktøj kører.
// En socket kan blive tavs uden at react-native-sse fyrer `error` (Android/
// proxy). Fire til fem mistede pings er nok til at gen-abonnere fra offset.
const SILENCE_TIMEOUT_MS = 25_000

export function startStream(request: StreamRequest, handlers: StreamHandlers): StreamControl {
  let activeRunId: string | null = null
  let offset = 0 // antal modtagne frames — server-frame-index til reconnect
  let gotStop = false
  let attempt = 0 // fortløbende reconnects UDEN fremgang
  let closed = false
  let current: EventSource<StreamEventName> | null = null
  let silenceTimer: ReturnType<typeof setTimeout> | null = null
  // Ved genoptag kendes runnet allerede; ellers bindes det af `bindRun`
  // når strømmen melder det (eller af første tilbud).
  const ack = nyRenderAck(request.config, request.sessionId, request.genoptag?.runId ?? '', Boolean(handlers.onRenderOffer))

  const clearSilenceTimer = () => {
    if (silenceTimer) clearTimeout(silenceTimer)
    silenceTimer = null
  }

  // Én header-bygger til alle `startStream`-veje: POST-start, genoptag og
  // den indbyggede reconnects subscribe. Render-ACK annonceres kun når
  // tilbuddet faktisk kan modtages og kvitteres — handler sat og token
  // til stede — ellers ville serveren udstede private tilbud til en
  // forbindelse der smider dem væk, og kvitteringen udeblive uden at
  // nogen kunne se hvorfor. Uden headeren udsteder serveren slet ingen
  // tilbud (samme kontrakt som Desk).
  const authHeaders = (json: boolean): Record<string, string> => {
    const h: Record<string, string> = {
      Accept: 'text/event-stream',
      [UI_CATALOG_HEADER]: String(UI_CATALOG_VERSION),
      ...renderAckHeaders(Boolean(handlers.onRenderOffer && request.config.authToken)),
    }
    if (json) h['Content-Type'] = 'application/json'
    if (request.config.authToken) h.Authorization = `Bearer ${request.config.authToken}`
    return h
  }

  const disconnect = (source: EventSource<StreamEventName>, event?: unknown) => {
    if (source !== current || gotStop || closed) return
    // Fence gamle callbacks STRAKS, også mens den nye forbindelse venter på
    // backoff. Ellers kan en sen frame flytte offset forbi uset indhold.
    current = null
    clearSilenceTimer()
    try { source.close() } catch { /* lukning er best effort */ }

    const status = (event as { xhrStatus?: number } | undefined)?.xhrStatus
    if (activeRunId && (status === 404 || status === 410)) {
      closed = true
      ack?.finish()
      handlers.onReconcile?.(status === 404 ? 'unknown' : 'pruned')
      return
    }
    if (status === 401 || status === 403) {
      closed = true
      ack?.finish()
      handlers.onError?.(new Error(errorDetail(event)))
      return
    }
    if (activeRunId && attempt < MAX_RECONNECTS) {
      attempt += 1
      // Ny forbindelse på vej: den dødes tilbud ugyldiggøres NU, ikke
      // først når den nye åbner — ellers kunne en flade i mellemtiden
      // kvittere en nonce serveren ikke længere kender. Den nye
      // forbindelse udsteder et friskt tilbud, og abonnementet i
      // `NativeRichBlock` får den stadig monterede flade til at prøve igen.
      ack?.reconnect()
      handlers.onReconnecting?.(attempt)
      const delay = 500 * 2 ** (attempt - 1)
      setTimeout(() => {
        if (closed) return
        const url = new URL(
          `/chat/runs/${encodeURIComponent(activeRunId as string)}/subscribe?from_idx=${offset}`,
          request.config.apiBaseUrl
        ).toString()
        current = new EventSource<StreamEventName>(url, {
          method: 'GET', pollingInterval: 0, headers: authHeaders(false)
        })
        attach(current)
      }, delay)
      return
    }
    closed = true
    ack?.finish()
    handlers.onInterrupted?.()
    const message = event ? errorDetail(event) : 'Streamen blev tavs uden fejlmelding'
    handlers.onError?.(new Error(message))
  }

  const armSilenceTimer = (source: EventSource<StreamEventName>) => {
    clearSilenceTimer()
    silenceTimer = setTimeout(() => disconnect(source), SILENCE_TIMEOUT_MS)
  }

  const attach = (source: EventSource<StreamEventName>) => {
    armSilenceTimer(source)
    for (const name of eventNames) {
      source.addEventListener(name, (event) => {
        // GENERATIONS-HEGN. Fase 10, kriterium 3: «fences late old-generation
        // callbacks».
        //
        // `attach()` kaldes igen ved hver genforbindelse, og den gamle
        // EventSource'ens lyttere fjernes ALDRIG — kun `close()` kaldes. En
        // sen frame fra en afloest kilde kunne derfor stadig koere hele
        // kroppen nedenfor.
        //
        // Den dyreste foelge var `offset`. Det er GENOPTAGELSES-MAERKET:
        // taeller to kilder den samme logiske frame hver sin gang, springer
        // naeste genforbindelse forbi indhold der aldrig blev vist. En tavs
        // mangel i samtalen, ikke en fejl nogen ser.
        //
        // Dertil: `attempt = 0` nulstiller backoff'en paa en doed forbindelse,
        // og `handlers.onEvent` skriver i reduceren.
        if (source !== current || closed) return

        const payload = event as SsePayloadEvent
        if (!payload.data) return
        let parsed: StreamEvent
        try {
          parsed = JSON.parse(String(payload.data)) as StreamEvent
        } catch (error) {
          handlers.onInterrupted?.()
          handlers.onError?.(
            error instanceof Error ? error : new Error('Malformed stream payload')
          )
          closed = true
          ack?.finish()
          clearSilenceTimer()
          current = null
          source.close()
          return
        }
        armSilenceTimer(source)
        if (name === 'flade_ack_offer' || parsed.type === 'flade_ack_offer') {
          // Privat, forbindelsesbundet kapabilitet: aldrig i reduceren,
          // aldrig i offset. Koordinatoren binder tilbuddet til denne
          // forbindelse; handleren får det også (main-kædens tur-
          // koordinator er samme instans, så offer() er idempotent her:
          // andet kald afvises som dublet-surface i pending).
          if ((parsed as { type?: string }).type === 'flade_ack_offer') {
            ack?.offer(parsed)
            try { handlers.onRenderOffer?.(parsed) } catch { /* ukendt ved forbrugerfejl */ }
          }
          return
        }
        offset = naesteOffset(offset, parsed)
        attempt = 0 // fremgang → nulstil reconnect-tæller (tillader mange reconnects på lange runs)
        // 'skipped' er et sentinel, ikke et run: sæt det aldrig som aktivt run.
        if (parsed.type === 'message_start' && parsed.message.id && parsed.message.id !== 'skipped') {
          activeRunId = parsed.message.id
          ack?.bindRun(parsed.message.id)
          handlers.onRunId?.(parsed.message.id)
        }
        if (
          parsed.type === 'system_event' &&
          parsed.kind === 'run' &&
          typeof parsed.payload.run_id === 'string'
        ) {
          activeRunId = parsed.payload.run_id
          ack?.bindRun(parsed.payload.run_id)
          handlers.onRunId?.(parsed.payload.run_id)
        }
        // Dedup-replay-kvittering (PR #66): verificer bindingen mod DENNE
        // foresporgsel (konto/generation er hegnet af source-fencen ovenfor
        // og den fangede config), foer den maa kvittere koeeposten. Et
        // mismatch er ikke en kvittering — det ignoreres som ukendt event.
        if (
          parsed.type === 'system_event' &&
          parsed.kind === 'dedup_receipt' &&
          request.clientMessageId &&
          parsed.payload.version === 1 &&
          parsed.payload.session_id === request.sessionId &&
          parsed.payload.client_message_id === request.clientMessageId &&
          typeof parsed.payload.message_id === 'string' && parsed.payload.message_id
        ) {
          handlers.onDedupReceipt?.({
            version: 1,
            sessionId: request.sessionId,
            clientMessageId: request.clientMessageId,
            messageId: String(parsed.payload.message_id),
            runId: typeof parsed.payload.run_id === 'string' ? parsed.payload.run_id : '',
            state: typeof parsed.payload.state === 'string' ? parsed.payload.state : '',
            outcome: typeof parsed.payload.outcome === 'string' ? parsed.payload.outcome : '',
          })
        }
        // Maal hvor jaevnt deltaerne NAAR frem (lib/streamTempo). Ren
        // bogfoering, ingen I/O — og aldrig i vejen for streamen.
        try { noterEvent(activeRunId || undefined) } catch { /* en maaling maa ikke vaelte en stream */ }
        handlers.onEvent(parsed)
        if (parsed.type === 'message_stop') {
          gotStop = true
          // Terminal: tilbuddet lever videre mens teksten pacés ud.
          ack?.finish()
          handlers.onComplete?.()
          closed = true
          clearSilenceTimer()
          current = null
          source.close()
        }
      })
    }

    source.addEventListener('error', (event) => {
      disconnect(source, event)
    })
  }

  if (request.genoptag) {
    // GENOPTAG: samme endpoint som den indbyggede reconnect bruger, så
    // rammerne, offset-tællingen, 404-håndteringen og backoff'en nedenfor
    // gælder uændret. Der sendes ingen besked — runnet kører allerede.
    activeRunId = request.genoptag.runId
    offset = Math.max(0, request.genoptag.fromIdx)
    const genUrl = new URL(
      `/chat/runs/${encodeURIComponent(activeRunId)}/subscribe?from_idx=${offset}`,
      request.config.apiBaseUrl
    ).toString()
    current = new EventSource<StreamEventName>(genUrl, {
      method: 'GET',
      pollingInterval: 0,
      headers: authHeaders(false)
    })
    attach(current)
    return {
      abort: () => {
        closed = true
        clearSilenceTimer()
        current?.close()
        current = null
        lukRenderAck(ack, gotStop)
      },
      getRunId: () => activeRunId,
      getOffset: () => offset
    }
  }

  const startUrl = new URL('/chat/stream/v2', request.config.apiBaseUrl).toString()
  current = new EventSource<StreamEventName>(startUrl, {
    method: 'POST',
    pollingInterval: 0,
    headers: authHeaders(true),
    body: JSON.stringify({
      message: request.message,
      session_id: request.sessionId,
      approval_mode: request.approvalMode ?? 'ask',
      // Se desk'ens tilsvarende linje: fladen følger med, så en godkendelse
      // finder tilbage hertil og ikke til skrivebordet.
      surface: 'mobil',
      thinking_mode: request.thinkingMode ?? 'think',
      mode: request.mode ?? 'chat',
      model: request.model ?? '',
      provider_choice: request.providerChoice ?? '',
      research_mode: request.researchMode ?? false,
      attachment_ids: request.attachmentIds ?? [],
      client_message_id: request.clientMessageId ?? ''
    })
  })
  attach(current)

  return {
    abort: () => {
      closed = true
      clearSilenceTimer()
      current?.close()
      current = null
      lukRenderAck(ack, gotStop)
    },
    getRunId: () => activeRunId,
    getOffset: () => offset
  }
}

/**
 * Følg en sessions live-stream (delte sessioner). Åbner en GET-SSE mod
 * /chat/sessions/{id}/live og fodrer de SAMME v2-frames ind i handlers — så
 * denne klient ser transcript + liveness live uanset HVEM (anden enhed, eller
 * Jarvis autonomt) der skriver i sessionen. Læser run_event_log (server-
 * authoritative, flag ON). 204 hvis intet aktivt run → onComplete med det samme.
 */
export function followSession(
  config: ApiConfig,
  sessionId: string,
  handlers: StreamHandlers,
  runId?: string
): StreamControl {
  // ChatScreen kender normalt run-id fra /chat/active-runs. Brug samme
  // offset-baserede genforbindelse som en egen send; den gamle passive follow
  // lukkede bare ved `error` og spillede hele runnet fra 0 ved næste poll.
  if (runId) {
    return startStream({ config, sessionId, message: '', genoptag: { runId, fromIdx: 0 } }, handlers)
  }
  let activeRunId: string | null = null
  let gotStop = false
  const ack = nyRenderAck(config, sessionId, '', Boolean(handlers.onRenderOffer))
  const url = new URL(
    runId
      ? `/chat/runs/${encodeURIComponent(runId)}/subscribe?from_idx=0`
      : `/chat/sessions/${encodeURIComponent(sessionId)}/live`,
    config.apiBaseUrl
  ).toString()
  // Tredje vej (passiv live-follow): samme render-ACK-handshake som
  // `startStream`, så et tilbud også kan udstedes på denne forbindelse.
  // `runId`-grenen ovenfor går gennem `startStream`s genoptag og får
  // headeren derfra.
  const headers: Record<string, string> = {
    Accept: 'text/event-stream',
    [UI_CATALOG_HEADER]: String(UI_CATALOG_VERSION),
    ...renderAckHeaders(Boolean(handlers.onRenderOffer && config.authToken)),
  }
  if (config.authToken) headers.Authorization = `Bearer ${config.authToken}`

  const source = new EventSource<StreamEventName>(url, {
    method: 'GET',
    pollingInterval: 0,
    headers
  })

  for (const name of eventNames) {
    source.addEventListener(name, (event) => {
      const payload = event as SsePayloadEvent
      if (!payload.data) return
      let parsed: StreamEvent
      try {
        parsed = JSON.parse(String(payload.data)) as StreamEvent
      } catch {
        return // tolerér enkelt-frame-parsefejl i en passiv follow
      }
      // 'skipped' er et sentinel (skip/replay), aldrig et aktivt run.
      if (parsed.type === 'message_start' && parsed.message.id && parsed.message.id !== 'skipped') {
        activeRunId = parsed.message.id
        ack?.bindRun(parsed.message.id)
        handlers.onRunId?.(parsed.message.id)
      }
      if (
        parsed.type === 'system_event' &&
        parsed.kind === 'run' &&
        typeof parsed.payload.run_id === 'string'
      ) {
        activeRunId = parsed.payload.run_id
        ack?.bindRun(parsed.payload.run_id)
        handlers.onRunId?.(parsed.payload.run_id)
      }
      if (parsed.type === 'flade_ack_offer') {
        ack?.offer(parsed)
        handlers.onRenderOffer?.(parsed)
      } else handlers.onEvent(parsed)
      if (parsed.type === 'message_stop') {
        gotStop = true
        ack?.finish()
        handlers.onComplete?.()
        source.close()
      }
    })
  }

  // En follow der lukker (run færdigt / intet aktivt run) er normalt — ikke en fejl.
  source.addEventListener('error', (event) => {
    // Ingen indbygget reconnect her: næste poll åbner en ny follow med en
    // ny koordinator, og serveren udsteder et friskt tilbud på den
    // forbindelse. Denne forbindelses tilbud får nådetiden fra `finish`.
    ack?.finish()
    const status = (event as { xhrStatus?: number }).xhrStatus
    if (status === 404 || status === 410) {
      handlers.onReconcile?.(status === 404 ? 'unknown' : 'pruned')
    } else if (status === 401 || status === 403 || status === 503) {
      handlers.onError?.(new Error(errorDetail(event)))
    } else {
      handlers.onComplete?.()
    }
    source.close()
  })

  return {
    // Passiv follow starter altid fra 0 og dedupes mod den gemte samtale.
    getOffset: () => 0,
    abort: () => {
      source.close()
      lukRenderAck(ack, gotStop)
    },
    getRunId: () => activeRunId
  }
}
