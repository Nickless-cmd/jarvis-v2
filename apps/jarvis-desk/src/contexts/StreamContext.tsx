import { TimingContext, type TurnTiming, type TimingTicket } from '../lib/turnTiming'
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { lavVaerdiLager, type VaerdiLager } from '../lib/vaerdiLager'
import { useRammeReducer } from '../lib/useRammeReducer'
import { startStream, type StreamControl, type StreamError, type SelectedSurface } from '../lib/streamClient'
import { cancelRun, approveTool, denyTool, followRun, getActiveRunSessions, getSession, hentVentendeGodkendelseOveralt } from '../lib/api'
import { afgoerAgentApproval, hentVentendeAgentGodkendelse } from '../lib/agentContractApi'
import { streamReducer, initialStreamState, type StreamStatus } from '../lib/streamReducer'
import type { StreamEvent, ContentBlock } from '../lib/sseProtocol'
import { lastTextBlock } from '../lib/blockHelpers'
import { afstemVentendeGodkendelse } from '../lib/ventendeGodkendelse'
import { useCanonicalError } from '../hooks/useCanonicalError'
import type { CanonicalError } from '../lib/canonicalError'
import { setStreamActive } from '../lib/sharedRead'
import { maaPolle } from '../lib/ro'
import { reportUnauthorized } from '../lib/authEvents'
import { RenderAckCoordinator } from '../lib/renderAck'
import { RenderAckContext } from '../lib/renderAckContext'
import { waitForSegment } from '../lib/segmentContinuation'
import { SessionContext } from './SessionContext'

/** Struktureret bruger-vendt fejl (unified fejl-system, central_error_envelope).
 *  Kommer fra backendens `error`-system_event ELLER klient-side StreamError. */
export interface StreamErrorInfo {
  code: string
  severity: 'info' | 'warning' | 'error' | 'critical'
  message: string
  fixHint: string
  retryable: boolean
  correlationId: string
}

/** En HANDLING der fejlede → struktureret fejl der siger hvad.
 *
 *  Bjørn 4/10-2026: «network error kan være meget, den er nødt til at vise en
 *  fejl.» `approve`/`deny` satte kun den rå `Error`, hvis tekst kommer fra
 *  browseren («Failed to fetch») eller fra `api.ts`' `Netværksfejl: …`. Et
 *  banner der siger «netværksfejl» uden at sige hvad man forsøgte, efterlader
 *  ham med et kryds og ingen handling.
 *
 *  Handlingen navngives derfor FØRST, og den tekniske årsag står efter som
 *  fix-hint — den er stadig nyttig når noget skal fejlfindes, men den er ikke
 *  overskriften.
 */
export function handlingTilInfo(handling: string, e: unknown): StreamErrorInfo {
  const raa = e instanceof Error ? e.message.trim() : String(e ?? '').trim()
  const net = /fetch|network|netværk|timeout|ECONN|ERR_/i.test(raa)
  return {
    code: net ? 'network' : 'unknown',
    severity: 'error',
    message: `${handling} — ${net ? 'ingen forbindelse til Jarvis.' : 'serveren svarede ikke som forventet.'}`,
    // Den raa tekst BEVARES. Den er det eneste der kan skelne «serveren er
    // nede» fra «tokenet er udloebet» naar nogen skal fejlfinde det.
    fixHint: raa ? `${net ? 'Tjek din forbindelse og prøv igen.' : 'Prøv igen.'} (${raa})`
                 : 'Prøv igen.',
    retryable: true,
    correlationId: '',
  }
}

/** Klient-side StreamError → samme envelope-form, så UI kun kender ÉN fejl-type. */
function errorToInfo(err: StreamError): StreamErrorInfo {
  const net = err.category === 'network'
  return {
    code: err.category,
    severity: net ? 'warning' : 'error',
    message: net
      ? 'Forbindelsen til Jarvis blev afbrudt.'
      : err.category === 'forbidden' || err.category === 'refused'
        ? err.message
      : err.category === 'auth'
        ? 'Din session er udløbet — log ind igen.'
        : err.category === 'rate_limit'
          ? 'For mange forespørgsler lige nu. Prøv igen om lidt.'
          : 'Der opstod en fejl i forbindelsen til Jarvis.',
    fixHint: net ? 'Jeg genforbinder automatisk — eller prøv igen.' : err.category === 'forbidden' || err.category === 'auth' ? '' : 'Prøv igen.',
    retryable: err.retryable,
    correlationId: '',
  }
}

/** Backendens `error`-system_event payload (central_error_envelope) → UI-form. */
function eventToErrorInfo(payload: Record<string, unknown>): StreamErrorInfo {
  const sev = String(payload.severity ?? 'error')
  return {
    code: String(payload.code ?? 'unknown'),
    severity: (['info', 'warning', 'error', 'critical'].includes(sev) ? sev : 'error') as StreamErrorInfo['severity'],
    message: String(payload.message ?? 'Der opstod en fejl.'),
    fixHint: String(payload.fix_hint ?? ''),
    retryable: Boolean(payload.retryable ?? true),
    correlationId: String(payload.correlation_id ?? ''),
  }
}

const _RECONNECT_BACKOFF_MS = [1000, 2000, 4000, 8000, 15000, 30000]

interface DeskRunBridge {
  setActiveRun?: (runId: string | null) => void
  setRunAuth?: (apiBaseUrl: string, authToken: string | null) => void
  setTrayAttention?: (on: boolean) => void
  notifyTaskDone?: (title: string, body: string) => void
}
function deskRunBridge(): DeskRunBridge | undefined {
  return (window as unknown as { jarvisDesk?: DeskRunBridge }).jarvisDesk
}

export interface SendOpts {
  timing?: TimingTicket
  sessionId: string
  approvalMode?: 'ask' | 'trust'
  thinkingMode?: 'think' | 'fast' | 'deep'
  attachmentIds?: string[]
  /** @-nævnte filer (struktureret) og projekt-binding — se StreamRequest. */
  fileRefs?: Array<{ path: string; rel: string }>
  projectId?: string | null
  mode?: 'chat' | 'cowork' | 'code'
  workspaceKind?: 'container' | 'workstation'
  workspaceRoot?: string
  /** Konkret model-id (owner kan vælge enhver; member sender flash/pro). */
  model?: string
  /** Provider-valg (KUN owner: "deepseek"|"ollama"). Member ignoreres server-side. */
  providerChoice?: string
  planMode?: boolean
}

export interface PendingApproval {
  approvalId: string
  tool: string
  action: string
  sessionId: string
  /** Hvilken AFGØRELSES-vej kortet skal bruge (14/10-2026).
   *
   *  Der findes to slags godkendelser, og de har hver sin rute:
   *
   *  * `tool`  — den gamle klasse. Serveren BLOKERER streamen indtil svar, og
   *    afgørelsen går over `/chat/approvals` (`approveTool`/`denyTool`).
   *  * `agent` — et kontrakt-bundet agents værktøjskald. Den blokerer INGEN
   *    stream; den parkerer et assignment, og afgørelsen går over
   *    `/agents/approvals/{id}/decision` med den `digest` der binder svaret til
   *    netop dét kald.
   *
   *  Uden dette felt kendte kortet kun den første vej. En agent-godkendelse
   *  nåede derfor ALDRIG kortet over composeren — den lå kun i
   *  notifikations-feedet, som Bjørn selv formulerede det: «nu dukker de kun op
   *  i notifikations feed». Samme post, to flader; kun den ene kunne svare.
   *
   *  Fraværende = `tool`: alle eksisterende kaldesteder er den gamle vej. */
  kind?: 'tool' | 'agent'
  /** Bindende digest for en agent-godkendelse. Ændres argumenterne, afviser
   *  serveren svaret og kræver et nyt kort — så et gammelt kort kan ikke
   *  godkende en handling nogen har ændret undervejs. */
  digest?: string
  /** Hvornår kortet ikke længere må bruges (ISO-tid, 25/10-2026).
   *
   *  Kommer fra serveren (`udloeb_tid`), som regner den af `created_at` +
   *  `DEFAULT_TTL_S` — samme grænse som `_er_udloebet` håndhæver. Kortet
   *  SKAL vise en nedtælling og rydde sig selv ved udløb: uden fristen blev
   *  et server-side udløb aldrig opdaget her, fordi effekten nedenfor holder
   *  op med at spørge så snart den HAR et kort. Resultatet var et kort Bjørn
   *  ikke kunne gøre noget ved — begge knapper ville fejle.
   *
   *  Tom/mangelful = ukendt alder. Kortet vises stadig, men uden nedtælling:
   *  en opdigtet frist ville være værre end ingen. */
  expiresAt?: string
}

export interface PendingAppAction {
  action: 'switch_to_code_mode' | 'request_full_access'
  reason: string
  originalMessage: string
}

export interface StreamContextValue {
  selectSurface: (sessionId: string, surface: SelectedSurface) => void
  selectedSurface: { sessionId: string; surface: SelectedSurface } | null
  status: StreamStatus
  /** Model/provider/lane det aktive/seneste run faktisk brugte (til footer). */
  activeModel: string
  activeProvider: string
  activeLane: string
  /** Session-id for det aktive run (kun mens status==='working'), ellers null. */
  workingSessionId: string | null
  /** Den session den SIDSTE lokale tur blev sendt i. Til forskel fra `workingSessionId` bliver
   *  den stående efter turen (blokkene gør også), så viewet kan se at tur-tilstanden tilhører
   *  en ANDEN session end den der vises. `null` = ingen lokal tur endnu. */
  turSessionId: string | null
  /** Token-forbrug fra seneste/aktive run (til context-ring #9). */
  /** Tokens — og turens tempo. `ttftMs`/`tokPerSek` er `null` indtil serveren
   *  har maalt dem; de kommer i `message_delta`, altsaa ved turens slutning.
   *  Maalt HOS OS og ikke hentet hos udbyderen, saa tallet betyder det samme
   *  gennem DeepSeek og Ollama Cloud. Se `core/services/svar_tempo`. */
  usage: { input: number; output: number; cacheHit: number; cacheMiss: number
           ttftMs: number | null; tokPerSek: number | null }
  blocks: ContentBlock[]
  provisionalText: string
  provisionalBlockIndex: number | null
  /**
   * Rundens overskrift slået op på tool-id — «Rettede fejl i login».
   * Skrevet af en lille lokal model på serveren, leveret ved næste rundes start.
   */
  rundeEtiketter?: Record<string, string>
  /** Tænke-resuméer slået op på kald-id (visningen «thinking»). */
  tankeResumeer?: Record<string, string>
  activeRunId: string | null
  /** Turens starttid (ms epoch), sat ved `message_start`. Uret i turhovedet
   *  måler turen — ikke komponentens montering (17/10-2026). */
  turStart: number | null
  /** Turens logiske identitet — uforanderlig gennem hele turen. Pacing-nøglen
   *  læses herfra, så et follow-up-run eller en ny `message_start` ikke kan
   *  nulstille pacens cursor (26/11-2026). */
  turId: string | null
  /** Turens sluttid (ms epoch), sat ved `message_stop`. Uret fryser her, så
   *  tiden bliver stående i hovedet efter strømmen er forbi (17/10-2026). */
  turSlut: number | null
  /** Serveren har bekræftet, at den synlige tekst nu er slutsvaret. */
  finalAnswerStarted: boolean
  /** SVAR-LÅSEN (Bjørn 28/10-2026): sand når svaret er begyndt at rulle ud, og
   *  bliver ALDRIG falsk igen inden for samme tur. Et follow-up-run efter
   *  slutsvaret må ikke folde hovedet ud og pace svaret forfra. */
  svarLaast: boolean
  /** Der er kommet arbejde EFTER svar-låsen — hovedet skal folde ud igen. */
  arbejdeEfterSvar: boolean
  elapsedMs: number
  workingStep: string | null
  /** Rundens autoritative nøgle som `workingStep` tilhører (se streamReducer). */
  workingStepRunde?: string | null
  recoveryNotice?: { reason: string; message: string; continuing: boolean }
  error: Error | null
  /** Struktureret bruger-vendt fejl (unified fejl-system). Render i ErrorBanner. */
  streamError: StreamErrorInfo | null
  /** Serverens katalog-handshake: 'text' = serveren leverer ren tekst (fallback), null = ukendt/endnu ikke set. */
  catalogMode: 'cards' | 'text' | null
  /** Kanonisk fejl-log (Fase 2) — til SystemHealth + transparens-log. */
  canonicalErrors: CanonicalError[]
  /** Nyeste ukvitterede kanoniske fejl (Fase 2) — til ErrorCard. */
  canonicalError: CanonicalError | null
  /** Ryd fejlen (X-knap). FIX: tidligere var dismiss en no-op. */
  clearError: () => void
  needsAttention: boolean
  send: (message: string, opts: SendOpts) => void
  abort: () => Promise<void>
  continueFromPartial: () => void
  /** Afventende godkendelse for den aktive samtale (eller et globalt agent-kort), ellers null. */
  pendingApproval: PendingApproval | null
  /** Afventende tool-godkendelser pr. samtale (22/12-2026), så hver samtale beholder sit eget kort. */
  pendingApprovals: Record<string, PendingApproval>
  approve: (approvalId: string) => void
  deny: (approvalId: string) => void
  /** Afventende app-action-anmodning (mode/permission-skift), ellers null. */
  pendingAppAction: PendingAppAction | null
  /** Ryd app-action-kortet (efter approve/deny). */
  clearAppAction: () => void
  /** Besked der skal gen-sendes efter et godkendt skift, ellers null. */
  autoContinue: string | null
  /** Arm en auto-continue (kaldes af kort-handler ved godkendelse). */
  armAutoContinue: (message: string) => void
  /** Forbrug + ryd auto-continue (kaldes af den view der gen-sender). */
  consumeAutoContinue: () => string | null
  /**
   * Vis et genoptagelses-varsel der IKKE kom fra den levende strøm.
   *
   * `run_recovery` findes kun som SSE-event, så et run der blev opgivet i går
   * — eller mens processen var død — fortalte aldrig nogen om det. Banneret
   * har stået klar hele tiden (`ChatView`, `stream.recoveryNotice`); det var
   * kun hentningen der manglede. Se `hentGenoptagelsesVarsel`.
   */
  visGenoptagelsesVarsel: (varsel: { reason: string; message: string; continuing: boolean }) => void
  /** Han trykkede varslet vaek. Se `GenoptagelsesVarsel`. */
  rydGenoptagelsesVarsel: () => void
  /**
   * Reaktioner Jarvis satte MENS turen kørte, nøglet på besked-id.
   * Se `liveReaktioner` i `StreamState` — de vises straks, og DB-pollen
   * overskriver dem ved næste hentning.
   */
  liveReaktioner?: Record<string, string>
}

/**
 * En transport-override (hung/reconnecting/interrupted/error) hører til ÉT run.
 * Uden run-id kunne en forældet override overleve sit run og holde composerens
 * send/stop-knap i «kører» (`runLever` tæller reconnecting/hung som arbejde).
 */
export type OverrideKind = 'hung' | 'interrupted' | 'error' | 'reconnecting'
export interface StreamOverride { kind: OverrideKind; runId: string | null }

/**
 * Hvad override bliver når run `terminalRunId` er terminalt. Samme run → ryddet.
 * Et ANDET (nyere) run → override urørt. Er den ene side ukendt (id'et nåede ikke
 * frem endnu), gælder generations-hegnet i kalderen: callbacken hører til samme tur.
 */
export function overrideEfterTerminal(o: StreamOverride | null, terminalRunId: string | null): StreamOverride | null {
  if (!o) return null
  if (o.runId && terminalRunId && o.runId !== terminalRunId) return o
  return null
}

// Konteksten bærer et LAGER, ikke selve værdien — se lib/vaerdiLager.
export const StreamContext = createContext<VaerdiLager<StreamContextValue> | null>(null)

export function StreamProvider({
  children,
  config,
}: {
  children: ReactNode
  config: { apiBaseUrl: string; authToken: string | null }
}) {
  // Én opdatering pr. frame, ikke pr. delta (lib/useRammeReducer).
  const [state, dispatch] = useRammeReducer(streamReducer, initialStreamState)
  const [error, setError] = useState<Error | null>(null)
  const [streamError, setStreamError] = useState<StreamErrorInfo | null>(null)
  const [catalogMode, setCatalogMode] = useState<'cards' | 'text' | null>(null)
  const canonical = useCanonicalError()  // Fase 2: canonical fejl-lag (parallelt m. streamError)
  const [selectedSurface, setSelectedSurface] = useState<{ sessionId: string; surface: SelectedSurface } | null>(null)
  const selectSurface = useCallback((sessionId: string, surface: SelectedSurface) => {
    setSelectedSurface({ sessionId, surface })
  }, [])
  const controlRef = useRef<StreamControl | null>(null)
  const timingRef = useRef<TurnTiming | null>(null)
  const [measurement, setMeasurement] = useState<TurnTiming | null>(null)
  useEffect(() => () => timingRef.current?.close(), [])
  const ackRef = useRef<RenderAckCoordinator | null>(null)
  const ackConfigRef = useRef({ baseUrl: config.apiBaseUrl, token: config.authToken })
  useLayoutEffect(() => {
    const previous = ackConfigRef.current
    if (previous.baseUrl !== config.apiBaseUrl || previous.token !== config.authToken) {
      setSelectedSurface(null)
      ackRef.current?.close()
      timingRef.current?.close()
      timingRef.current = null
      setMeasurement(null)
      ackRef.current = null
      setAckCoordinator(null)
      ackConfigRef.current = { baseUrl: config.apiBaseUrl, token: config.authToken }
    }
  }, [config.apiBaseUrl, config.authToken])
  const sessionContext = useContext(SessionContext)
  const sessionContextRef = useRef(sessionContext)
  sessionContextRef.current = sessionContext
  useEffect(() => { setSelectedSurface(null) }, [sessionContext?.activeId])
  const [ackCoordinator, setAckCoordinator] = useState<RenderAckCoordinator | null>(null)
  useEffect(() => () => { ackRef.current?.close(); ackRef.current = null }, [])
  const runIdRef = useRef<string | null>(null)
  const startedAtRef = useRef<number>(0)
  const [elapsedMs, setElapsedMs] = useState(0)
  // Status hung/interrupted/error/reconnecting kommer fra streamClient-handlers, ikke reducer.
  const [override, setOverride] = useState<StreamOverride | null>(null)
  const saetOverride = useCallback((kind: OverrideKind) => setOverride({ kind, runId: runIdRef.current }), [])
  /** Run `terminalRunId` er terminalt: ryd override for SAMME run, aldrig et nyere. */
  const afslutOverride = useCallback((terminalRunId: string | null = runIdRef.current) =>
    setOverride((o) => overrideEfterTerminal(o, terminalRunId)), [])
  // Netværks-reconnect (re-attach til det LEVENDE run via followRun — IKKE re-POST).
  const reconnectCtrlRef = useRef<{ abort: () => void; getOffset?: () => number } | null>(null)
  const endedSegments = useRef(new Set<string>())
  const cursor = useRef<{ id: string; offset: number } | null>(null)
  // GENERATIONER. Fase 10, kriterium 3: «fences late old-generation callbacks».
  //
  // Begge controller-refs blev FOER overskrevet uden at den forrige blev
  // afbrudt, saa to strømme dispatchede ind i den samme reducer samtidig.
  // Et tal pr. ref goer det muligt for en callback at spoerge «er jeg stadig
  // den aktuelle?» — en ref-sammenligning duer ikke, fordi callback'en er
  // lukket om en vaerdi der er sat FOER tildelingen returnerer.
  const reconnectGenRef = useRef(0)
  const controlGenRef = useRef(0)
  const reconnectAttemptRef = useRef(0)
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // Synkront hegn for et klik fra et kort, som React er ved at afmontere.
  // State alene er for sent i den ene event-loop-runde, hvor forbindelsen netop
  // er kommet tilbage, men det gamle Genoptag-element stadig kan modtage klik.
  const connectionHealthyRef = useRef(false)
  const sessionRef = useRef<string | null>(null)
  // Hvilken session det aktive run hører til — så Sidebar kan vise en
  // arbejds-indikator på den, også når en ANDEN session er fremme (#8).
  const [workingSessionId, setWorkingSessionId] = useState<string | null>(null)
  const [turSessionId, setTurSessionId] = useState<string | null>(null)
  // 22/12-2026: Pr. session i stedet for ét globalt slot. Før erstattede et
  // kort fra session B kortet fra session A, og send()/message_stop i B
  // ryddede A's kort. Agent-kort (kind === 'agent') bor i eget slot fordi de
  // ikke blokerer en stream og vises overalt med vilje.
  const [pendingApprovals, setPendingApprovals] = useState<Record<string, PendingApproval>>({})
  const [pendingAgentApproval, setPendingAgentApproval] = useState<PendingApproval | null>(null)
  /** Samme poster læst gennem refs: `approve`/`deny` og opsamlingen skal kunne
   *  se hvad der venter, uden at skifte identitet hver gang et kort kommer eller ryger. */
  const pendingApprovalsRef = useRef<Record<string, PendingApproval>>({})
  const pendingAgentApprovalRef = useRef<PendingApproval | null>(null)
  useLayoutEffect(() => { pendingApprovalsRef.current = pendingApprovals }, [pendingApprovals])
  useLayoutEffect(() => { pendingAgentApprovalRef.current = pendingAgentApproval }, [pendingAgentApproval])

  const saetSessionApproval = useCallback((kort: PendingApproval) => {
    const sid = kort.sessionId
    setPendingApprovals((prev) => {
      const eks = prev[sid]
      if (eks && eks.approvalId === kort.approvalId && eks.expiresAt === kort.expiresAt) return prev
      return { ...prev, [sid]: kort }
    })
  }, [])

  const rydSessionApproval = useCallback((sessionId: string | null | undefined) => {
    if (sessionId === null || sessionId === undefined) return
    setPendingApprovals((prev) => {
      if (!(sessionId in prev)) return prev
      const { [sessionId]: _fjernet, ...rest } = prev
      return rest
    })
  }, [])

  const aktivSessionId = sessionContext?.activeId ?? null
  const pendingApproval = useMemo<PendingApproval | null>(() => {
    if (aktivSessionId) {
      return pendingApprovals[aktivSessionId] ?? pendingAgentApproval ?? null
    }
    if (sessionContext) {
      // SessionContext er monteret, men ingen samtale er åben:
      // tool-kort hører til en bestemt samtale, mens agent-kort vises overalt.
      return pendingAgentApproval ?? null
    }
    // Uden SessionContext (fx isolerede StreamProvider-tests): foretræk den
    // seneste turs session, ellers seneste gemte tool-kort, ellers agent-kort.
    if (turSessionId && pendingApprovals[turSessionId]) return pendingApprovals[turSessionId]
    const alle = Object.values(pendingApprovals)
    return alle[alle.length - 1] ?? pendingAgentApproval ?? null
  }, [aktivSessionId, sessionContext, turSessionId, pendingApprovals, pendingAgentApproval])
  const [pendingAppAction, setPendingAppAction] = useState<PendingAppAction | null>(null)
  const [autoContinue, setAutoContinue] = useState<string | null>(null)
  const autoContinueRef = useRef<string | null>(null)

  const stopFollowing = useCallback(() => {
    reconnectGenRef.current++
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current)
    reconnectTimerRef.current = null
    reconnectCtrlRef.current?.abort()
    reconnectCtrlRef.current = null
  }, [])
  useEffect(() => () => { controlGenRef.current++; stopFollowing() }, [stopFollowing])

  // Netværks-reconnect: re-attach til det LEVENDE run via followRun (GET /live SSE)
  // i stedet for at re-POSTe beskeden (= dublet). Backoff 1s→30s, vent på 'online'
  // hvis vi er offline. Serverens run kører videre detached (A3) → vi følger det bare.
  const reattach = useCallback((sessionId: string, recovering = false) => {
    connectionHealthyRef.current = false
    const previous = runIdRef.current ?? controlRef.current?.getRunId() ?? null
    if (previous && !runIdRef.current) runIdRef.current = previous
    const planned = recovering || (!!previous && endedSegments.current.has(previous))
    stopFollowing()
    const minKoersel = controlGenRef.current
    const minGen = reconnectGenRef.current
    const erAktuel = () => reconnectGenRef.current === minGen && controlGenRef.current === minKoersel
    const delay = _RECONNECT_BACKOFF_MS[Math.min(reconnectAttemptRef.current, _RECONNECT_BACKOFF_MS.length - 1)]
    const arm = () => {
      if (!erAktuel()) return
      if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        const onOnline = () => {
          window.removeEventListener('online', onOnline)
          if (erAktuel()) reattach(sessionId)
        }
        window.addEventListener('online', onOnline, { once: true })
        reconnectCtrlRef.current = { abort: () => window.removeEventListener('online', onOnline) }
        return
      }
      let sawStop = false
      let segmentRecovering = false
      const id = runIdRef.current
      const offset = id && cursor.current?.id === id ? cursor.current.offset
        : id && controlRef.current?.getRunId() === id ? controlRef.current.getOffset?.() : 0
      reconnectCtrlRef.current = followRun(
        { apiBaseUrl: config.apiBaseUrl, authToken: config.authToken },
        sessionId,
        (e: StreamEvent) => {
          if (!erAktuel()) return
          if (e.type === 'message_start' || e.type === 'content_block_delta') {
            connectionHealthyRef.current = true
            reconnectAttemptRef.current = 0
            setOverride(null) // genforbundet og streamer igen
          }
          if (e.type === 'system_event' && e.kind === 'error') {
            const payload = (e.payload || {}) as Record<string, unknown>
            setStreamError(eventToErrorInfo(payload))
            canonical.addFromEventPayload(payload)
            saetOverride('error')
          }
          if (e.type === 'message_delta') segmentRecovering = e.delta.stop_reason === 'recovering'
          if (e.type === 'message_stop') {
            sawStop = true
            if (segmentRecovering) return
            rydSessionApproval(sessionId)
            afslutOverride()
          }
          dispatch(e)
        },
        (reason) => {
          if (!erAktuel()) return
          const offset = reconnectCtrlRef.current?.getOffset?.()
          if (id && offset !== undefined) cursor.current = { id, offset }
          reconnectCtrlRef.current = null
          if (reason === 'terminal' && sawStop && segmentRecovering) {
            reattach(sessionId, true)
          } else if (reason === 'terminal' && sawStop) {
            reconnectAttemptRef.current = 0
            afslutOverride()
            dispatch({ type: 'message_stop' } as StreamEvent)
            deskRunBridge()?.setActiveRun?.(null)
          } else if (reason === 'reconcile' || reason === 'idle') {
            if (endedSegments.current.size) {
              // En fortsættelse kan allerede være ryddet fra streamloggen.
              // Kun dens egen opgave må afgøre om vi er færdige.
              reattach(sessionId, true)
              return
            }
            // 404/410/204 er ikke en terminal frame. Hent begge autoriteter før
            // UI'et slipper working: transcriptet kan være færdigt, eller et nyt
            // stabilt run-id kan være dukket op under proces-genstarten.
            const cfg = { apiBaseUrl: config.apiBaseUrl, authToken: config.authToken }
            const fulgteRun = runIdRef.current
            void Promise.all([getSession(cfg, sessionId), getActiveRunSessions(cfg)])
              .then(([snapshot, active]) => {
                if (!erAktuel()) return
                const live = active.find((item) => item.session_id === sessionId && item.run_id)
                if (live && (!fulgteRun || live.run_id === fulgteRun)) {
                  runIdRef.current = live.run_id
                  reconnectAttemptRef.current = 0
                  reattach(sessionId)
                  return
                }
                // Et persisteret svar med dette run-id bekræfter afslutning;
                // 410 alene kan også betyde stale owner og beviser ikke fejl.
                const beskeder = snapshot?.messages ?? []
                const svarFindes = !!fulgteRun && beskeder.some(
                  (m) => m.role === 'assistant' && m.run_id === fulgteRun,
                )
                if (svarFindes) {
                  reconnectAttemptRef.current = 0
                  afslutOverride()
                  dispatch({ type: 'message_stop' } as StreamEvent)
                  deskRunBridge()?.setActiveRun?.(null)
                  return
                }
                // An absent transcript row and active-runs entry do not prove
                // failure: a live producer can be temporarily undiscoverable.
                // Keep the existing run and its rendered content while retrying.
                reconnectAttemptRef.current += 1
                reattach(sessionId)
              })
              .catch(() => {
                if (!erAktuel()) return
                saetOverride('error')
              })
          } else {
            reconnectAttemptRef.current = 0
            setStreamError({ code: 'network', severity: 'warning',
              message: 'Kunne ikke genforbinde til Jarvis.',
              fixHint: 'Tjek din forbindelse og prøv igen.', retryable: true, correlationId: '' })
            saetOverride('error')
          }
        },
        id,
        ...(offset || endedSegments.current.size ? [{ fromIndex: offset, ended: endedSegments.current }] as const : []),
      )
    }

    if (!planned) {
      saetOverride('reconnecting')
      reconnectTimerRef.current = setTimeout(arm, delay)
      return
    }

    // 'recovering' afslutter kun ét segment. Det er ikke et transportbrud.
    // Følg aldrig det lukkede id igen, heller ikke ved et manuelt genforsøg.
    setOverride(null)
    const clearNotice = () => dispatch({
      type: 'system_event', kind: 'run_recovery', payload: { ryddet: true },
    } as unknown as StreamEvent)
    const unresolved = (reason: 'offline' | 'failed_terminal' | 'unconfirmed' = 'unconfirmed') => {
      clearNotice()
      // Afslut den lokale visning under fejlen. Ellers viser et lukket
      // fejlbanner en evig arbejdsindikator uden nogen aktiv læser.
      rydSessionApproval(sessionId)
      dispatch({ type: 'message_stop' } as StreamEvent)
      const message = reason === 'offline' ? 'Kunne ikke kontakte Jarvis.'
        : reason === 'failed_terminal' ? 'Fortsættelsen mislykkedes.'
        : 'Jarvis kunne ikke bekræfte fortsættelsen.'
      setStreamError({ code: reason === 'offline' ? 'network' : 'continuation_unconfirmed', severity: 'warning',
        message,
        fixHint: 'Tjek samtalen igen, før du sender noget nyt.', retryable: false, correlationId: '' })
      saetOverride('error')
      deskRunBridge()?.setActiveRun?.(null)
    }
    if (!previous) { unresolved(); return }
    endedSegments.current.add(previous)
    reconnectCtrlRef.current = waitForSegment(config, sessionId, previous, endedSegments.current, result => {
      if (!erAktuel()) return
      reconnectCtrlRef.current = null
      if (result.state === 'successor') {
        runIdRef.current = result.run_id
        cursor.current = null
        reconnectAttemptRef.current = 0
        deskRunBridge()?.setActiveRun?.(result.run_id)
        arm()
      } else if (result.state === 'completed' || result.state === 'cancelled') {
        clearNotice()
        rydSessionApproval(sessionId)
        dispatch({ type: 'message_stop' } as StreamEvent)
        deskRunBridge()?.setActiveRun?.(null)
        const current = sessionContextRef.current
        if (current?.activeId === sessionId) void current.refreshMessages()
      } else {
        unresolved(result.state)
      }
    })
  }, [config, saetOverride, afslutOverride, rydSessionApproval, stopFollowing])

  // FIX (Bjørn 2026-06-23): X-knappen på fejl-banneret var en no-op. Ryd nu fejlen
  // RIGTIGT — afbryd evt. reconnect og forlad error/reconnecting-status.
  const clearError = useCallback(() => {
    stopFollowing()
    reconnectAttemptRef.current = 0
    setError(null)
    setStreamError(null)
    canonical.dismiss()
    setOverride((o) => (o && (o.kind === 'error' || o.kind === 'reconnecting') ? null : o))
  }, [canonical.dismiss, stopFollowing])

  const send = useCallback((message: string, opts: SendOpts) => {
    setError(null)
    setStreamError(null)
    canonical.dismiss()
    stopFollowing()
    endedSegments.current.clear()
    cursor.current = null
    sessionRef.current = opts.sessionId
    connectionHealthyRef.current = false
    reconnectAttemptRef.current = 0
    setOverride(null)
    // 22/12-2026: Ryd kun DENNE samtales eget tool-kort ved ny afsendelse —
    // et afventende kort i en anden samtale (eller et globalt agent-kort) må ikke ryddes.
    rydSessionApproval(opts.sessionId)
    setPendingAppAction(null)
    autoContinueRef.current = null
    setAutoContinue(null)
    setWorkingSessionId(opts.sessionId)
    setTurSessionId(opts.sessionId)
    runIdRef.current = null
    startedAtRef.current = Date.now()
    // Nulstil den synlige tur ved SEND — ikke først når serveren senere har
    // tildelt et run-id. Første message_start har ofte tomt id og kan derfor
    // ikke alene skelne et nyt run fra et replay af det gamle.
    ackRef.current?.close()
    const ackTurn = config.authToken && globalThis.crypto?.randomUUID ? globalThis.crypto.randomUUID() : ''
    const ack = ackTurn && config.authToken
      ? new RenderAckCoordinator(config.apiBaseUrl, config.authToken, opts.sessionId, fetch, () => performance.now(), ackTurn,
          sessionId => {
            const current = sessionContextRef.current
            if (current?.activeId === sessionId) void current.refreshMessages()
          })
      : null
    timingRef.current?.finish('interrupted')
    const timing = opts.timing?.(config, opts.sessionId, opts.mode ?? 'chat', ackTurn) ?? null
    timingRef.current = timing
    setMeasurement(timing)
    ackRef.current = ack
    setAckCoordinator(ack)
    dispatch({ type: 'system_event', kind: 'client_turn_start', payload: { ackTurn } })
    deskRunBridge()?.setRunAuth?.(config.apiBaseUrl, config.authToken)
    const minKoersel = ++controlGenRef.current
    controlRef.current?.abort()
    const koerslenErAktuel = () => controlGenRef.current === minKoersel
    let segmentRecovering = false
    let pauseHistoryRequested = false
    const selection = selectedSurface
    setSelectedSurface(null)
    controlRef.current = startStream(
      {
        apiBaseUrl: config.apiBaseUrl,
        authToken: config.authToken,
        sessionId: opts.sessionId,
        message,
        selectedSurface: selection?.sessionId === opts.sessionId ? selection.surface : undefined,
        approvalMode: opts.approvalMode,
        thinkingMode: opts.thinkingMode,
        attachmentIds: opts.attachmentIds,
        fileRefs: opts.fileRefs,
        projectId: opts.projectId,
        mode: opts.mode,
        workspaceKind: opts.workspaceKind,
        workspaceRoot: opts.workspaceRoot,
        model: opts.model,
        providerChoice: opts.providerChoice,
        planMode: opts.planMode,
        ...(timing ? { timing } : {}),
        autoReconnect: false,
      },
      {
        ...(ack ? { onRenderOffer: (offer: unknown) => { if (koerslenErAktuel()) ack.offer(offer) } } : {}),
        onEvent: (e: StreamEvent) => {
          if (!koerslenErAktuel()) return
          if (ack && e.type === 'content_block_start' && e.content_block.type === 'text') ack.noteBlock(e.index, e.content_block.blok_id)
          if (e.type === 'system_event' && e.kind === 'routine_pause_available' && !pauseHistoryRequested) {
            const payload = (e.payload || {}) as Record<string, unknown>
            const current = sessionContextRef.current
            const credentials = ackConfigRef.current
            if (runIdRef.current && payload.run_id === runIdRef.current && current?.activeId === opts.sessionId &&
                credentials.baseUrl === config.apiBaseUrl && credentials.token === config.authToken && config.authToken) {
              pauseHistoryRequested = true
              void current.refreshMessages()
            }
          }
          if (e.type === 'message_delta') segmentRecovering = e.delta.stop_reason === 'recovering'
          connectionHealthyRef.current = true
          // En frame er landet: er vi ved at genforbinde, er vi det ikke
          // laengere. Uden dette ville «genforbinder» blive haengende paa
          // skaermen resten af turen.
          setOverride((n) => (n && (n.kind === 'reconnecting' || n.kind === 'hung') ? null : n))
          // Fang approval_request (code/cowork, permission=ask) → vis ApprovalCard.
          // Serveren blokerer streamen indtil approve/deny; ryd ved næste tur-slut.
          if (e.type === 'system_event' && e.kind === 'approval_request') {
            const p = (e.payload || {}) as { approval_id?: string; tool?: string; message?: string; detail?: string; session_id?: string }
            if (p.approval_id) {
              saetSessionApproval({
                approvalId: p.approval_id,
                tool: p.tool || 'tool',
                action: [p.message, p.detail].filter(Boolean).join('\n') || p.tool || '',
                // 22/12-2026: serverens egen session_id vinder over send-opts.
                // Var senden bundet til en anden samtale end runnet, er det
                // runnets sandhed der afgoer hvor kortet hoerer til.
                sessionId: p.session_id || opts.sessionId,
                kind: 'tool',
              })
            }
          } else if (e.type === 'system_event' && e.kind === 'app_action_request') {
            const p = (e.payload || {}) as { action?: string; reason?: string; original_message?: string }
            if (p.action === 'switch_to_code_mode' || p.action === 'request_full_access') {
              setPendingAppAction({
                action: p.action,
                reason: p.reason || '',
                originalMessage: p.original_message || '',
              })
            }
          } else if (e.type === 'system_event' && e.kind === 'error') {
            // Unified fejl-system: backendens envelope → struktureret bruger-fejl.
            const payload = (e.payload || {}) as Record<string, unknown>
            setStreamError(eventToErrorInfo(payload))
            canonical.addFromEventPayload(payload)
            saetOverride('error')
          } else if (e.type === 'message_stop') {
            // A segment can stop while the same logical turn is recovering.
            // Do not settle the reducer or close pending approvals yet.
            if (segmentRecovering) return
            // BEMÆRK: pendingAppAction ryddes IKKE her — kortet skal blive
            // stående efter Jarvis afslutter turen, til brugeren klikker.
            // 22/12-2026: Ryd kun DENNE samtales eget tool-kort — aldrig et kort
            // fra en anden samtale.
            rydSessionApproval(opts.sessionId)
            afslutOverride()
          }
          dispatch(e)
        },
        onCatalogHandshake: ({ mode }) => { if (koerslenErAktuel()) setCatalogMode(mode) },
        onRunId: (id) => {
          if (!koerslenErAktuel()) return
          connectionHealthyRef.current = true
          runIdRef.current = id
          deskRunBridge()?.setActiveRun?.(id)
        },
        // Fase 10: klienten genforbinder nu til et koerende run fra sit
        // vandmaerke. Uden denne linje ville genforbindelsen vaere USYNLIG —
        // skaermen stod stille indtil 90s-vagten fyrede «haengt».
        onReconnecting: () => {
          if (!koerslenErAktuel()) return
          timing?.finish('reconnect')
          ack?.reconnect()
          connectionHealthyRef.current = false
          saetOverride('reconnecting')
        },
        onHung: () => {
          if (!koerslenErAktuel()) return
          connectionHealthyRef.current = false
          saetOverride('hung')
        },
        onInterrupted: () => {
          if (!koerslenErAktuel()) return
          timing?.finish('interrupted')
          ack?.close()
          connectionHealthyRef.current = false
          // streamClient har udtoemt sin cursor-genoptagelse. Proev nu den
          // sikre session-reattach, foer vi viser det manuelle sidste-udvej-kort.
          if (sessionRef.current) reattach(sessionRef.current)
          else saetOverride('interrupted')
        },
        onError: (err) => {
          if (!koerslenErAktuel()) return
          timing?.finish('interrupted')
          ack?.close()
          if (err.statusCode === 401) reportUnauthorized()
          // Netværksfejl → genforbind AUTOMATISK til det levende run (re-attach,
          // ikke re-POST). Andre fejl → vis struktureret fejl-banner.
          if (err.category === 'network' && err.retryable && sessionRef.current) {
            reconnectAttemptRef.current = 0
            reattach(sessionRef.current)
          } else {
            setError(err)
            setStreamError(errorToInfo(err))
            canonical.addFromStreamError(err)
            saetOverride('error')
            deskRunBridge()?.setActiveRun?.(null)
          }
        },
        onComplete: () => {
          if (!koerslenErAktuel()) return
          if (segmentRecovering && opts.sessionId) {
            timing?.finish('reconnect')
            ack?.close()
            reattach(opts.sessionId, true)
            return
          }
          timing?.complete()
          ack?.finish()
          connectionHealthyRef.current = true
          // Ren afslutning (message_stop, bruger-abort eller 404 på resume = runnet er
          // færdigt server-side) er terminal for DETTE run: en gammel hung/reconnecting
          // må ikke overleve den.
          afslutOverride()
          deskRunBridge()?.setActiveRun?.(null)
          // Terminal-garanti klient-side: ved bruger-abort kappes forbindelsen
          // lokalt, så serverens message_stop aldrig når frem → status ville
          // hænge på 'working' (liveness/thinking spinner). Tving 'done'.
          // Idempotent: backendens egen message_stop sætter også 'done'.
          dispatch({ type: 'message_stop' } as StreamEvent)
        },
      },
    )
  }, [config, selectedSurface, reattach, stopFollowing, saetOverride, afslutOverride, saetSessionApproval, rydSessionApproval, canonical.dismiss, canonical.addFromStreamError, canonical.addFromEventPayload])

  const abort = useCallback(async () => {
    timingRef.current?.finish('interrupted')
    ackRef.current?.close()
    const runId = runIdRef.current ?? controlRef.current?.getRunId()
    stopFollowing()
    const minKoersel = controlGenRef.current
    // R3: server-cancel FØR lokal abort. Men hvis runnet allerede er dødt
    // server-side (proces-/loop-død) fejler cancelRun — det MÅ ikke blokere
    // den lokale oprydning (→ onComplete → message_stop → 'done'), ellers
    // hænger liveness/thinking videre (Bjørn 2026-06-13). Swallow fejlen.
    if (runId) { try { await cancelRun(config, runId) } catch { /* allerede død */ } }
    // Et nyt send under cancelRun ejer både transporten og sit godkendelseskort.
    if (controlGenRef.current !== minKoersel) return
    // Ignorér sene rammer fra både den stoppede stream og dens genforbindelse.
    controlGenRef.current++
    rydSessionApproval(sessionRef.current)
    controlRef.current?.abort()
    // Stop også en evt. igangværende reconnect (bruger valgte at afbryde).
    reconnectAttemptRef.current = 0
    // Brugerens stop er terminal for DET run der blev stoppet. Under reconnect/hung
    // kommer der ingen onComplete (forbindelsen er væk), så override ville hænge.
    afslutOverride(runId)
    dispatch({ type: 'message_stop' } as StreamEvent)
    deskRunBridge()?.setActiveRun?.(null)
  }, [config, afslutOverride, rydSessionApproval, stopFollowing])

  const continueFromPartial = useCallback(() => {
    // Et sent klik fra et kort, der er ved at forsvinde, maa aldrig starte en
    // parallel stream eller rydde status paa en allerede sund forbindelse.
    if (connectionHealthyRef.current) return
    if (sessionRef.current) reattach(sessionRef.current)
  }, [reattach])

  /** Afgør det ventende kort — ad den vej posten kom fra.
   *
   *  Der findes to slags godkendelser, og de har hver sin rute (14/10-2026). Kortet
   *  kender kun `approvalId`; slagsen bor i tilstanden. Uden denne forgrening ville et
   *  agent-kort blive sendt til tool-ruten, som ikke kender posten — og afgørelsen
   *  ville forsvinde uden at nogen opdagede det.
   *
   *  `kind` er fraværende på alt der kom før feltet fandtes, og betyder `tool`. */
  const afgoer = useCallback((approvalId: string, decision: 'approve' | 'deny') => {
    const fejl = (e: unknown) => {
      setError(e as Error)
      setStreamError(handlingTilInfo(decision === 'approve' ? 'Kunne ikke godkende' : 'Kunne ikke afvise', e))
    }
    const agentPost = pendingAgentApprovalRef.current
    if (agentPost?.approvalId === approvalId && agentPost.kind === 'agent') {
      setPendingAgentApproval((cur) => (cur?.approvalId === approvalId ? null : cur))
      void afgoerAgentApproval(config, approvalId, decision, agentPost.digest || '', agentPost.sessionId).catch(fejl)
      return
    }
    // 22/12-2026: Ryd kun det afgjorte kort i pr.-session-kortet — andre
    // samtalers afventende kort forbliver urørte.
    setPendingApprovals((prev) => {
      let aendret = false
      const naeste: Record<string, PendingApproval> = {}
      for (const [sid, kort] of Object.entries(prev)) {
        if (kort.approvalId === approvalId) { aendret = true; continue }
        naeste[sid] = kort
      }
      return aendret ? naeste : prev
    })
    void (decision === 'approve' ? approveTool(config, approvalId) : denyTool(config, approvalId)).catch(fejl)
  }, [config])
  const approve = useCallback((approvalId: string) => afgoer(approvalId, 'approve'), [afgoer])
  const deny = useCallback((approvalId: string) => afgoer(approvalId, 'deny'), [afgoer])

  const clearAppAction = useCallback(() => setPendingAppAction(null), [])
  const armAutoContinue = useCallback((message: string) => {
    autoContinueRef.current = message
    setAutoContinue(message)
  }, [])
  const consumeAutoContinue = useCallback((): string | null => {
    const msg = autoContinueRef.current
    autoContinueRef.current = null
    setAutoContinue(null)
    return msg
  }, [])

  // Snapshot-resync (scenarie 44): reduceren har set et hul i flade-revisionerne
  // og droppet patchen. Hent den gemte tur, som er sandheden, én gang pr. hul.
  const resyncNoegleRef = useRef<string | null>(null)
  useEffect(() => {
    const gap = state.snapshotResync
    if (!gap) { resyncNoegleRef.current = null; return }
    const noegle = 'kilde' in gap
      ? `${state.activeRunId}:${gap.kilde}:${gap.taeller}`
      : `${state.activeRunId}:${gap.surfaceId}:${gap.forventet}:${gap.modtaget}`
    if (resyncNoegleRef.current === noegle) return
    resyncNoegleRef.current = noegle
    void sessionContextRef.current?.refreshMessages()
  }, [state.snapshotResync, state.activeRunId])

  const status: StreamStatus = override?.kind ?? state.status

  // Elapsed-timer mens status='working'.
  useEffect(() => {
    if (status !== 'working') return
    const id = setInterval(() => setElapsedMs(Date.now() - startedAtRef.current), 500)
    return () => clearInterval(id)
  }, [status])

  // Poll-backoff mens Jarvis streamer (Bjørn 17. aug 2026): desk'ens baggrundspolls
  // (active-runs/central-realtime/costs-daily fra ~9 komponenter) sultede vores EGEN
  // SSE-læser → forbindelsen døde → serveren cancellerede runet midt-flugt og Jarvis'
  // arbejde blev kasseret. Mens et run kører skruer vi baggrundsstøjen ned.
  // Opsamling af et kort vi aldrig så (20/9-2026). Kortet kommer som et
  // live-event; er streamen ikke forbundet i det øjeblik — genforbindelse,
  // nyåbnet vindue, et svar der kørte videre efter en afbrydelse — ser vi det
  // aldrig, og Jarvis står bare og hænger mens kortet ligger på telefonen.
  //
  // Derfor spørger vi selv — og vi spørger PÅ TVÆRS AF SAMTALER.
  //
  // Første udgave (samme dag) havde to gates: desks egen stream skulle være
  // 'working', og kortet skulle høre til netop den session. Bjørn samme
  // aften: «der ligger en jeg ikke kan få lov at se som skal godkendes, den
  // holder hans run». Målt i det øjeblik: FIRE kort ventede, alle i en
  // samtale desk ikke streamede. Begge gates lukkede dem ude.
  //
  // Vi finder ejerens kort uanset det aabne vindue og gemmer dets sessionId,
  // saa kun den tilhoerende chat tegner det. Vi spoerger gennem `maaPolle`,
  // saa et skjult vindue falder til ro
  // i stedet for at banke løs. Har vi allerede et kort, holder vi op.
  //
  // Vi spørger OGSÅ mens vi holder et kort (12/11-2026). Før holdt effekten op
  // så snart den havde ét, og kortet ryddes ellers kun af message_stop, nyt
  // send, eget klik eller udløb (3600 s). Blev det afgjort et andet sted —
  // notifikations-feedet, telefonen — stod det tilbage og blokerede
  // opsamlingen af alle de næste. Målt på CT105: 19 godkendelser på 12
  // minutter, alle afgjort i feedet. Afstemningen bor i `lib/ventendeGodkendelse`.
  useEffect(() => {
    if (!config.apiBaseUrl) return
    const cfg = { apiBaseUrl: config.apiBaseUrl, authToken: config.authToken }
    let levende = true
    let tommeISnor = 0
    const spoerg = () => {
      // Kun rolige intervaller når vinduet er skjult eller han er gået fra
      // det — men ALDRIG helt slukket: et kort der venter, venter uanset om
      // desk selv har en tur i gang.
      if (!maaPolle('ventende-godkendelse', 4000, { ignorerSkjult: true, loftMs: 20_000 })) return
      void hentVentendeGodkendelseOveralt(cfg).then((k) => {
        if (!levende) return
        if (k) {
          // 22/12-2026: Afstem mod netop DENNE samtales slot, så et kort fra
          // session B lægges ind under B uden at fortrænge kortet i session A.
          const holdt = pendingApprovalsRef.current[k.sessionId] ?? null
          const afstemt = afstemVentendeGodkendelse(holdt, k, tommeISnor)
          tommeISnor = afstemt.tommeISnor
          if (afstemt.handling === 'skift') {
            saetSessionApproval({ approvalId: k.approvalId, tool: k.tool, action: k.action, sessionId: k.sessionId, kind: 'tool', expiresAt: k.expiresAt })
          }
        } else {
          // Intet tool-kort venter på serveren overhovedet: to tomme svar i træk
          // rydder tool-slottene (aldrig agent-slottet).
          const holdte = Object.values(pendingApprovalsRef.current)
          const afstemt = afstemVentendeGodkendelse(holdte[0] ?? null, null, tommeISnor)
          tommeISnor = afstemt.tommeISnor
          if (afstemt.handling === 'ryd') setPendingApprovals({})
        }
        // Spørg AGENT-vejen (14/10-2026): en agent-godkendelse blokerer ingen
        // stream, så den kommer ALDRIG som et live-event i denne samtale — den
        // venter i lageret indtil nogen svarer.
        // 22/12-2026: Agent-kort bor i eget slot (vises overalt med vilje), så
        // et tool-kort i en samtale spærrer ikke opsamlingen af agent-kort.
        if (!pendingAgentApprovalRef.current) {
          void hentVentendeAgentGodkendelse(cfg).then((a) => {
            if (levende && a && !pendingAgentApprovalRef.current) setPendingAgentApproval({ ...a, kind: 'agent' })
          })
        }
      })
    }
    const id = window.setInterval(spoerg, 2000)
    spoerg()
    return () => { levende = false; window.clearInterval(id) }
  }, [config.apiBaseUrl, config.authToken, saetSessionApproval])

  // Et kort må ikke kunne hænge (25/10-2026).
  //
  // Effekten ovenfor holder op med at spørge så snart den HAR et kort — det er
  // med vilje (ellers ville den banke på hvert 2. sekund for et kort den godt
  // kender). Prisen var at et udløb der skete på SERVEREN aldrig blev opdaget
  // her: `pendingApproval` blev stående, og Bjørn sad med et kort hvor BÅDE
  // «Godkend» og «Afvis» ville fejle, fordi posten for længst var for gammel.
  //
  // Fristen kommer fra serveren (`expires_at`), så vi gætter ikke. Løber den
  // ud, rydder vi kortet — og så begynder effekten ovenfor at spørge igen,
  // hvilket er præcis hvad vi vil: der kan ligge et NYT kort bag det gamle.
  //
  // `+6s` så «fristen løb ud» kan SES: kortet viser tilstanden og forsvinder
  // derefter. Et kort der bare forsvandt ville være lige så uigennemsigtigt
  // som et kort der hang.
  useEffect(() => {
    const timere: number[] = []
    const udloebneSessioner: string[] = []
    const nu = Date.now()

    for (const [sid, kort] of Object.entries(pendingApprovals)) {
      if (!kort.expiresAt) continue
      const ms = Date.parse(kort.expiresAt) - nu
      if (!Number.isFinite(ms)) continue
      if (ms <= 0) {
        udloebneSessioner.push(sid)
      } else {
        const kortId = kort.approvalId
        timere.push(window.setTimeout(() => {
          setPendingApprovals((prev) => {
            if (prev[sid]?.approvalId !== kortId) return prev
            const { [sid]: _fjernet, ...rest } = prev
            return rest
          })
        }, ms + 6000))
      }
    }

    if (udloebneSessioner.length > 0) {
      setPendingApprovals((prev) => {
        let aendret = false
        const naeste = { ...prev }
        for (const sid of udloebneSessioner) {
          if (sid in naeste) { delete naeste[sid]; aendret = true }
        }
        return aendret ? naeste : prev
      })
    }

    if (pendingAgentApproval?.expiresAt) {
      const ms = Date.parse(pendingAgentApproval.expiresAt) - nu
      if (Number.isFinite(ms)) {
        const agentId = pendingAgentApproval.approvalId
        if (ms <= 0) {
          setPendingAgentApproval((cur) => (cur?.approvalId === agentId ? null : cur))
        } else {
          timere.push(window.setTimeout(() => {
            setPendingAgentApproval((cur) => (cur?.approvalId === agentId ? null : cur))
          }, ms + 6000))
        }
      }
    }

    return () => { for (const t of timere) window.clearTimeout(t) }
  }, [pendingApprovals, pendingAgentApproval])

  useEffect(() => {
    setStreamActive(status === 'working')
    return () => setStreamActive(false)
  }, [status])

  const needsAttention =
    (status === 'working' || status === 'hung' || status === 'interrupted') &&
    typeof document !== 'undefined' &&
    document.hidden

  // Systray attention-prik følger needsAttention (Jarvis vil noget mens
  // vinduet er skjult/ude af fokus).
  useEffect(() => {
    deskRunBridge()?.setTrayAttention?.(needsAttention)
  }, [needsAttention])

  // Native "opgave færdig"-notifikation: fyrer hver gang et run går
  // working → done (uanset vindue-fokus, jf. Bjørns valg).
  const prevStatusRef = useRef<StreamStatus>('idle')
  useEffect(() => {
    if (prevStatusRef.current === 'working' && status === 'done') {
      if (state.recoveryNotice) {
        const title = state.recoveryNotice.reason === 'shutdown'
          ? 'Checkpoint bevaret'
          : state.recoveryNotice.continuing
            ? 'Jarvis fortsætter'
            : 'Jarvis kunne ikke fortsætte'
        deskRunBridge()?.notifyTaskDone?.(title, state.recoveryNotice.message.slice(0, 180))
      } else {
        const lastText = lastTextBlock(state.blocks)
        const body = (lastText?.text || '').trim().slice(0, 140) || 'Opgaven er færdig.'
        deskRunBridge()?.notifyTaskDone?.('Jarvis er færdig', body)
      }
    }
    prevStatusRef.current = status
  }, [status, state.blocks, state.recoveryNotice])

  // Et varsel hentet over HTTP lægges ind ad SAMME vej som strømmens eget, så
  // der kun er én måde et varsel kan opstå på. Det ryddes tre steder, og de
  // dækker hver sin situation: en tur der sluttede rent (`message_delta`), et
  // nyt run der er gået i gang (`message_start`), og han selv (herunder).
  const visGenoptagelsesVarsel = useCallback(
    (varsel: { reason: string; message: string; continuing: boolean }) => {
      dispatch({
        type: 'system_event',
        kind: 'run_recovery',
        payload: varsel,
      } as unknown as StreamEvent)
    },
    [dispatch],
  )

  const rydGenoptagelsesVarsel = useCallback(() => {
    dispatch({
      type: 'system_event',
      kind: 'run_recovery',
      payload: { ryddet: true },
    } as unknown as StreamEvent)
  }, [dispatch])

  const value = useMemo<StreamContextValue>(
    () => ({
      status,
      activeModel: state.model,
      activeProvider: state.provider,
      activeLane: state.lane,
      blocks: state.blocks,
      provisionalText: state.provisionalText,
      provisionalBlockIndex: state.provisionalBlockIndex,
      rundeEtiketter: state.rundeEtiketter,
      tankeResumeer: state.tankeResumeer,
      activeRunId: state.activeRunId,
      turStart: state.turStart,
      turId: state.turId,
      turSlut: state.turSlut,
      finalAnswerStarted: state.finalAnswerStarted,
      svarLaast: state.svarLaast,
      arbejdeEfterSvar: state.arbejdeEfterSvar,
      workingSessionId: status === 'working' ? workingSessionId : null,
      turSessionId,
      usage: state.usage,
      elapsedMs,
      workingStep: state.workingStep,
      workingStepRunde: state.workingStepRunde,
      recoveryNotice: state.recoveryNotice,
      error,
      streamError,
      catalogMode,
      canonicalErrors: canonical.errors,
      canonicalError: canonical.current,
      clearError,
      needsAttention,
      selectSurface,
      selectedSurface,
      send,
      abort,
      continueFromPartial,
      pendingApproval,
      pendingApprovals,
      approve,
      deny,
      pendingAppAction,
      clearAppAction,
      autoContinue,
      armAutoContinue,
      consumeAutoContinue,
      visGenoptagelsesVarsel,
      rydGenoptagelsesVarsel,
      liveReaktioner: state.liveReaktioner,
    }),
    [selectSurface, selectedSurface, status, state.model, state.provider, state.lane, state.blocks, state.provisionalText, state.provisionalBlockIndex, state.rundeEtiketter, state.tankeResumeer, state.activeRunId, state.finalAnswerStarted, state.svarLaast, state.arbejdeEfterSvar, workingSessionId, turSessionId, state.usage, elapsedMs, state.workingStep, state.workingStepRunde, state.recoveryNotice, state.liveReaktioner, error, streamError, catalogMode, canonical.errors, canonical.current, clearError, needsAttention, send, abort, continueFromPartial, pendingApproval, pendingApprovals, approve, deny, pendingAppAction, clearAppAction, autoContinue, armAutoContinue, consumeAutoContinue, visGenoptagelsesVarsel, rydGenoptagelsesVarsel],
  )
  // Lageret oprettes én gang med den første værdi og opdateres efter hver
  // commit. Konteksten selv ændrer sig aldrig (lib/vaerdiLager).
  const lager = useRef<VaerdiLager<StreamContextValue> | null>(null)
  if (lager.current === null) lager.current = lavVaerdiLager(value)
  useLayoutEffect(() => { lager.current!.saet(value) }, [value])
  return <TimingContext.Provider value={measurement}><RenderAckContext.Provider value={ackCoordinator}><StreamContext.Provider value={lager.current}>{children}</StreamContext.Provider></RenderAckContext.Provider></TimingContext.Provider>
}
