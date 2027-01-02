import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { LayoutAnimation } from 'react-native'
import { useReducedMotion } from '../lib/useReducedMotion'
import { approveTool, cancelRun, denyTool, getActiveRunSnapshot, hentVentendeGodkendelse } from '../lib/apiClient'
import { blocksToPersisted } from '../lib/blocksToPersisted'
import type { ApprovalViewModel } from '../components/ApprovalCard'
import type { ContentBlock } from '../lib/sseProtocol'
import { denseBlocks } from '../lib/blockHelpers'
import type { PersistedBlock } from '../lib/persistedBlocks'
import { beginRenderAckTurn, endRenderAckTurn } from '../lib/renderAckStore'
import { followSession, startStream, type StreamControl, type StreamHandlers } from '../lib/streamClient'
import { hentEllerOpretRenderAck, type RenderAckCoordinator } from '../lib/renderAck'
import {
  initialStreamState,
  streamReducer,
  type StreamState,
  type StreamStatus
} from '../lib/streamReducer'
import type { ApiConfig, ChatMessage } from '../lib/types'
import { useSessions } from './SessionContext'

interface StreamContextValue {
  state: StreamState
  completed: { runId: string; text: string } | null
  hasPendingSend: () => boolean
  approval: ApprovalViewModel | null
  lastError: string | null
  /** Struktureret bruger-vendt fejl (unified fejl-system). Render i ErrorBanner. */
  streamError: StreamErrorInfo | null
  /** Ryd fejlen (luk-knap). */
  clearError: () => void
  reconnecting: boolean
  send: (
    config: ApiConfig,
    sessionId: string,
    message: string,
    opts?: {
      voiceMode?: boolean
      onAccepted?: (runId: string) => void
      onVoiceAnswer?: (text:string) => void
      onRejected?: (error: Error) => void
      model?: string
      providerChoice?: string
      attachmentIds?: string[]
      /**
       * Vedhæftningerne som blokke, så den OPTIMISTISKE besked kan vise dem
       * straks.
       *
       * `MessageList` læser brugerens billeder ud af `content_json`. Uden
       * blokkene her stod den lokale besked tom, og billedet dukkede først op
       * da serverens persisterede kopi overtog den — altså ved run-slut (målt
       * 27/9-2026; samme fejl sad i desk).
       */
      attachmentBlocks?: PersistedBlock[]
      mode?: 'chat' | 'cowork' | 'code'
      thinkingMode?: 'think' | 'fast' | 'deep'
      approvalMode?: 'ask' | 'trust'
      researchMode?: boolean
    }
  ) => void
  /** Saml et ventende godkendelses-kort op på tværs af samtaler. */
  opsamlVentende: (config: ApiConfig) => Promise<void>
  stop: (config: ApiConfig) => Promise<void>
  approve: (config: ApiConfig) => Promise<void>
  deny: (config: ApiConfig) => Promise<void>
  /** Følg en sessions live-stream (delte sessioner): se transcript + liveness
   * live uanset hvem der skriver. Passiv — afbrydes automatisk af send(). */
  follow: (config: ApiConfig, sessionId: string, runId?: string) => void
  stopFollow: () => void
  /** Mobil lifecycle: slip den lokale SSE når appen backgrounder, men lad
   * server-runnet leve videre. Foreground sync/follow samler op igen. */
  detachForBackground: () => void
  /** Kobl paa igen naar appen kommer tilbage og runnet stadig koerer.
   *  Returnerer true hvis der var noget at genoptage. */
  genoptagKoerende: (config: ApiConfig) => boolean
  /** Samtalen den nuvaerende stroem (send eller follow) tilhoerer. null = ingen. */
  ejerSession: string | null
  /** Skift til en anden samtale: slip stroemmen lokalt hvis den tilhoerer en
   *  anden. Server-runnet koerer videre; pollen kobler paa igen ved retur. */
  forladSession: (sessionId: string | null) => void
  /** Koldstart/reconnect: rekonstruér research-statusfladen fra et snapshot
   * (spec §9.3). Stream-events er hints; DB-snapshot er autoritet efter reconnect. */
  restoreResearch: (snapshot: {
    runId: string
    status: string
    tier?: string
    completedTasks?: number
    totalTasks?: number
    sources?: number
    warning?: string
    quality?: string
  }) => void
}

/** Hvordan runtime forsøger at rette fejlen (central_error_envelope.recoverable).
 *  Styrer hvilken system-handlings-linje ErrorCard viser. */
export type StreamErrorRecoverable = 'auto' | 'retry' | 'user_action' | 'degraded' | 'permanent' | ''

/** Struktureret bruger-vendt fejl (unified fejl-system, central_error_envelope).
 *  Fra backendens `error`-system_event ELLER en terminal klient-fejl. */
export interface StreamErrorInfo {
  code: string
  /** Kanonisk fejl-kind (fx `stream.cutoff`, `provider.timeout`) — familie-taksonomi. */
  kind: string
  severity: 'info' | 'warning' | 'error' | 'critical'
  message: string
  fixHint: string
  retryable: boolean
  correlationId: string
  /** Runtime-selvhelbreds-status (auto/retry/…): driver system-handlings-linjen. */
  recoverable: StreamErrorRecoverable
  /** Fejlens omfang (fx `run`, `session`, `runtime`) — kontekst i transparens. */
  scope: string
}

const RECOVERABLES: StreamErrorRecoverable[] = ['auto', 'retry', 'user_action', 'degraded', 'permanent']

/** Backendens `error`-payload (central_error_envelope) → UI-form. */
function eventToErrorInfo(payload: Record<string, unknown>): StreamErrorInfo {
  const sev = String(payload.severity ?? 'error')
  const rec = String(payload.recoverable ?? '')
  return {
    code: String(payload.code ?? 'unknown'),
    kind: String(payload.kind ?? payload.code ?? 'unknown'),
    severity: (['info', 'warning', 'error', 'critical'].includes(sev) ? sev : 'error') as StreamErrorInfo['severity'],
    message: String(payload.message ?? 'Der opstod en fejl.'),
    fixHint: String(payload.fix_hint ?? ''),
    retryable: Boolean(payload.retryable ?? true),
    correlationId: String(payload.correlation_id ?? ''),
    recoverable: (RECOVERABLES.includes(rec as StreamErrorRecoverable) ? rec : '') as StreamErrorRecoverable,
    scope: String(payload.scope ?? '')
  }
}

/** Terminal klient-fejl (efter at den indbyggede reconnect er opbrugt) → UI-form. */
function clientErrorToInfo(_err: Error | undefined): StreamErrorInfo {
  return {
    code: 'stream',
    kind: 'stream.disconnected',
    severity: 'error',
    message: 'Forbindelsen til Jarvis blev afbrudt.',
    fixHint: 'Tjek din forbindelse og prøv igen.',
    retryable: true,
    correlationId: '',
    recoverable: 'retry',
    scope: 'session'
  }
}

const StreamContext = createContext<StreamContextValue | null>(null)

// TTS må kun få svartekst. Historikkens samlede assistantText omfatter også
// tænkning, og den sidste delta kan komme i samme frame som message_stop.
export function voiceText(blocks: ContentBlock[]): string {
  return denseBlocks(blocks).flatMap(block => block.type === 'text' ? [block.text] : []).join(' ').trim()
}

function blocksToAssistantText(blocks: ContentBlock[]): string {
  // denseBlocks: `blocks` kan være sparsomt (foldede tool_result-content-blokke
  // efterlader `undefined`-huller). Rå `.map` ville ramme hullet og crashe på
  // `block.type`. `block &&` er defense-in-depth oveni.
  return denseBlocks(blocks)
    .map((block) => {
      if (block && block.type === 'text') return block.text
      if (block && block.type === 'thinking') return block.thinking
      return ''
    })
    .join('')
}

export function StreamProvider({ children }: { children: ReactNode }) {
  const { appendLocalMessage, select } = useSessions()
  const [state, setState] = useState(initialStreamState())
  const [completed, setCompleted] = useState<StreamContextValue['completed']>(null)
  const sendGeneration = useRef(0)
  const [approval, setApproval] = useState<ApprovalViewModel | null>(null)
  const [lastError, setLastError] = useState<string | null>(null)
  const [streamError, setStreamError] = useState<StreamErrorInfo | null>(null)
  const [reconnecting, setReconnecting] = useState(false)
  const control = useRef<StreamControl | null>(null)
  const followControl = useRef<StreamControl | null>(null)
  const followedRunRef = useRef<string | null>(null)
  // GENERATION. Fase 10, kriterium 3: «fences late old-generation callbacks».
  //
  // `follow()` afbryder den forrige, men handler-closuren havde ingen
  // identitets-kontrol. En sen `onEvent` fra den afbrudte kunne derfor stadig
  // skrive i tilstanden — og rejse en GODKENDELSES-dialog for et kald ingen
  // venter paa mere.
  //
  // Vaerre: `onComplete`/`onError` satte `followControl.current = null`
  // UBETINGET. En gammel follows sene afslutning gjorde dermed den NYE
  // uafbrydelig, fordi `stopFollow` ikke laengere havde noget at kalde abort paa.
  const followGen = useRef(0)
  const stateRef = useRef(state)
  const persistedRunRef = useRef<string | null>(null)
  const reducedRef = useRef(false)
  reducedRef.current = useReducedMotion()
  /** Hvad baggrunds-nedrivningen efterlod. Offset SKAL laeses foer
   *  `abort()`, ellers forsvinder det med streamClientens closure — og saa
   *  kan et run kun genoptages fra 0, hvilket afspiller hele turen igen. */
  const baggrundRef = useRef<{ runId: string; offset: number } | null>(null)
  /** Hvilken samtale stroemmen tilhoerer (17/9-2026). Tilstanden er FAELLES
   *  for alle samtaler; uden ejeren viste en ny samtale den forrige samtales
   *  live-svar, stod paa «arbejder» og lagde beskeden i koe. */
  const ejerRef = useRef<string | null>(null)
  const [ejerSession, setEjerSession] = useState<string | null>(null)
  const saetEjer = (sid: string | null) => { ejerRef.current = sid; setEjerSession(sid) }

  // Tekst-deltaer samles til højst cirka 30 renders/s. På en 120 Hz-telefon
  // gav «én pr. frame» næsten fuld belastning af Hermes/JS-tråden, mens
  // Androids tegnings-tråd havde god luft. Status og approvals vises straks.
  // stateRef opdateres for HVER delta, så ingen tekst går tabt.
  const MIN_TEXT_FRAME_MS = 33
  const sidstRenderet = useRef(performance.now())
  const planlagtRender = useRef<{ raf: number; timer: ReturnType<typeof setTimeout> } | null>(null)
  useEffect(() => () => {
    // Ingen forsinkede frames, lyd eller svar fra den forrige konto.
    // Afmeld kun forbindelsen på mobilen. Serverens opgaver kører videre.
    sendGeneration.current++
    followGen.current++
    const pending = planlagtRender.current
    if (pending) {
      cancelAnimationFrame(pending.raf)
      clearTimeout(pending.timer)
      planlagtRender.current = null
    }
    control.current?.abort()
    followControl.current?.abort()
  }, [])
  const toemRender = (nu = performance.now()) => {
    const p = planlagtRender.current
    if (p) { cancelAnimationFrame(p.raf); clearTimeout(p.timer); planlagtRender.current = null }
    sidstRenderet.current = nu
    setState(stateRef.current)
  }
  const paaFrame = (nu: number) => {
    if (!planlagtRender.current) return
    const sidst = sidstRenderet.current
    if (nu - sidst < MIN_TEXT_FRAME_MS) {
      planlagtRender.current.raf = requestAnimationFrame(paaFrame)
      return
    }
    toemRender(nu)
  }
  const updateState = (next: StreamState | ((current: StreamState) => StreamState)) => {
    const forrige = stateRef.current
    const resolved = typeof next === 'function' ? next(forrige) : next
    stateRef.current = resolved
    // Begge tekstveje samles: bekræftede blok-deltaer og foreløbige synteser.
    // Uden den sidste vej rendrer React én gang pr. lille provider-chunk.
    // Alt andet — statusskift, gendannet research, fejl — vises med det samme.
    const kunDelta = resolved.status === forrige.status && resolved.research === forrige.research
      && resolved.activeRunId === forrige.activeRunId
      && (resolved.blocks !== forrige.blocks || resolved.provisionalText !== forrige.provisionalText)
    if (!kunDelta) {
      toemRender()
      return
    }
    if (!planlagtRender.current) {
      planlagtRender.current = { raf: requestAnimationFrame(paaFrame), timer: setTimeout(() => toemRender(), 100) }
    }
  }

  const persistAssistantSnapshot = (status: StreamStatus) => {
    const current = stateRef.current
    const assistantText = blocksToAssistantText(current.blocks).trim()
    const runId = current.activeRunId ?? control.current?.getRunId() ?? 'local'

    if (status === 'done' && current.activeRunId && current.activeRunId !== 'skipped' && !current.skipTur) {
      setCompleted({ runId: current.activeRunId, text: voiceText(current.blocks) })
    } else setCompleted(null)

    if (assistantText && persistedRunRef.current !== runId) {
      persistedRunRef.current = runId
      appendLocalMessage({
        id: `local-assistant-${runId}-${Date.now()}`,
        role: 'assistant',
        content: assistantText,
        created_at: new Date().toISOString(),
        // BLOKKENE FØLGER MED. Uden dem forsvandt tænkningen og
        // værktøjsrækkerne i det sekund svaret var færdigt — `blocks` ryddes
        // lige nedenfor — og kom først igen når sessionen blev hentet fra
        // serveren, typisk ved næste app-start. Serveren gemmer det samme;
        // det her er ikke en ny sandhed, bare den samme uden at vente.
        content_json: blocksToPersisted(current.blocks)
      })
    }

    // Afløsningen (levende → gemt række) ændrer listens højde: arbejdsrækkerne foldes sammen og svaret/fladen står i fuld
    // højde. LayoutAnimation SKAL sættes FØR tilstandsskiftet, ellers når den ikke at fange layoutpasset (målt 22/12-2026:
    // ±180 px i to billeder ved turens slut). Se også `MessageList` (fold, MVCP-pause).
    if (status === 'done' && !reducedRef.current) LayoutAnimation.configureNext(LayoutAnimation.create(240, 'easeInEaseOut', 'opacity'))
    updateState((prev) => ({ ...prev, status, blocks: [] }))
    // Send afsluttet → frigiv send-controlleren, så en passiv live-attach
    // (delt-session sync) må køre igen. control.current != null ⟺ aktiv send.
    control.current = null
  }

  /** Handlerne deles af send() og genoptagKoerende(): begge foder de SAMME
   *  frames ind i reduceren, saa et genoptaget run opfoerer sig praecis som
   *  et der aldrig blev afbrudt. */
  const lavHandlers = (config?: ApiConfig, sessionId?: string, voiceAnswer?: (text:string)=>void): StreamHandlers => {
    const generation = ++sendGeneration.current
    const current = () => generation === sendGeneration.current
    // Render-ACK: koordinatoren oprettes ved foerste tilbud (config+session
    // kendes foerst her) og registreres globalt, saa monterede flader kan
    // kvittere gennem den. Den lever videre efter message_stop, mens
    // teksten pacés ud — finish() giver den 120 s naade som Desk.
    let ack: RenderAckCoordinator | null = null
    return {
      onRenderOffer: (offer) => {
        if (!current() || !config || !sessionId) return
        if (!ack) ack = hentEllerOpretRenderAck(config, sessionId)
        ack.offer(offer)
      },
      onReconnecting: () => { if (current()) setReconnecting(true) },
      onEvent: (event) => {
        if (!current()) return
        // Ubetinget: enhver indkommende frame = forbindelsen er i live igen.
        // (Ikke `if (reconnecting)` — closuren fanger en forældet
        // reconnecting-værdi fra send-tidspunktet, så guarden ryddede aldrig
        // banneret. setReconnecting(false) er en no-op hvis allerede false.)
        setReconnecting(false)
        if (event.type === 'system_event' && event.kind === 'approval_request') {
          const eventSid = typeof event.payload.session_id === 'string' ? event.payload.session_id : ''
          setApproval({
            approvalId: String(event.payload.approval_id ?? ''),
            tool: String(event.payload.tool ?? ''),
            message: String(event.payload.message ?? 'Jarvis beder om tilladelse.'),
            detail:
              typeof event.payload.detail === 'string' ? event.payload.detail : undefined,
            // 22/12-2026: serverens egen session_id vinder over send-sessionen,
            // praecis som i desk's StreamContext — saa kortet bindes til runnets
            // sandhed og kan gates til sin egen samtale i ChatScreen.
            sessionId: eventSid || sessionId || ejerRef.current || undefined
          })
        } else if (event.type === 'system_event' && event.kind === 'error') {
          // Unified fejl-system: backendens envelope → struktureret bruger-fejl.
          const info = eventToErrorInfo(event.payload as Record<string, unknown>)
          setStreamError(info)
          setLastError(info.message)
        }
        updateState((prev) => streamReducer(prev, event))
        // Scenarie 44: tabte/udeladte rammer → hent den gemte tur (sandheden).
        const resyncSid = sessionId || ejerRef.current
        if (event.type === 'system_event' && (event.kind === 'relay_gap' || event.kind === 'projection_omitted') && config && resyncSid) {
          void select(config, resyncSid, true).catch(() => undefined)
        }
        if (event.type === 'message_stop') {
          ack?.finish()
          sendGeneration.current++
          // Bind final speech to this POST. The outer message id and the inner
          // run id can differ, and persistence clears blocks before React renders.
          const snapshot = stateRef.current
          const text = voiceAnswer && !snapshot.skipTur ? voiceText(snapshot.blocks) : ''
          persistAssistantSnapshot('done')
          if (text) voiceAnswer?.(text)
        }
      },
      onInterrupted: () => { if (current()) persistAssistantSnapshot('interrupted') },
      onReconcile: () => {
        if (!current()) return
        const sid = sessionId || ejerRef.current
        if (!config || !sid) {
          persistAssistantSnapshot('interrupted')
          return
        }
        const savedOffset = control.current?.getOffset() ?? 0
        setReconnecting(true)
        void Promise.all([select(config, sid, true), getActiveRunSnapshot(config)])
          .then(([, runs]) => {
            if (!current()) return
            const live = runs.find((item) => item.sessionId === sid && item.runId)
            if (live) {
              control.current?.abort()
              control.current = startStream(
                {
                  config,
                  sessionId: sid,
                  message: '',
                  genoptag: { runId: live.runId, fromIdx: savedOffset }
                },
                lavHandlers(config, sid)
              )
              return
            }
            setReconnecting(false)
            control.current = null
            updateState((prev) => ({ ...prev, status: 'done', blocks: [] }))
          })
          .catch((error) => {
            if (!current()) return
            setReconnecting(false)
            const err = error instanceof Error ? error : new Error(String(error))
            const info = clientErrorToInfo(err)
            setStreamError(info)
            setLastError(info.message)
            updateState((prev) => ({ ...prev, status: 'error' }))
          })
      },
      onError: (err) => {
        if (!current()) return
        // Fyrer FØRST når den indbyggede reconnect (offset-baseret re-attach)
        // er opbrugt → ægte terminal fejl. Struktureret + retryable.
        setReconnecting(false)
        const info = clientErrorToInfo(err)
        setStreamError(info)
        setLastError(err?.message ?? info.message)
        persistAssistantSnapshot('error')
      }
    }
  }

  const value = useMemo<StreamContextValue>(
    () => ({
      state,
      completed: state.status === 'done' && state.activeRunId === completed?.runId ? completed : null,
      hasPendingSend: () => control.current !== null || stateRef.current.status === 'working',
      approval,
      /** Saml et ventende kort op på tværs af samtaler — og bevar dets
       *  `sessionId`, så kun den tilhørende samtale tegner det (22/12-2026).
       *
       *  Kortet kom før KUN ud af streamen, så det fandtes udelukkende på den
       *  enhed der tilfældigvis streamede kørslen. Bjørn 20/9-2026: «jeg måtte
       *  tænde testtelefonen for at få det kort som hverken desk eller min egen
       *  mobil viste». Testtelefonen var hægtet på samtalen; hans egen var ikke.
       *
       *  Vi beholder et allerede holdt kort med samme `approvalId` (stream-kortet
       *  bærer den fulde detalje), men skifter hvis serveren melder et andet
       *  ventende kort — så et skjult kort fra en anden samtale ikke blokerer
       *  et nyt kort for den åbne samtale. */
      opsamlVentende: async (config: ApiConfig) => {
        const k = await hentVentendeGodkendelse(config)
        if (!k) return
        setApproval((prev) => (
          prev && prev.approvalId === k.approvalId
            ? prev
            : {
                approvalId: k.approvalId,
                tool: k.tool,
                message: 'Jarvis beder om tilladelse.',
                detail: k.detail || undefined,
                sessionId: k.sessionId || undefined,
              }
        ))
      },
      lastError,
      streamError,
      clearError: () => { setStreamError(null); setLastError(null) },
      reconnecting,
      send: (config, sessionId, message, opts) => {
        const local: ChatMessage = {
          id: `local-${Date.now()}`,
          role: 'user',
          content: message,
          created_at: new Date().toISOString(),
          // Blokkene følger med fra FØRSTE sekund. Uploaden er allerede færdig
          // når beskeden sendes, så `attachment_id` kan hentes straks — der er
          // intet at vente på. Uden dem var beskeden tom for billeder indtil
          // serverens persisterede kopi overtog den.
          content_json: opts?.attachmentBlocks?.length ? opts.attachmentBlocks : undefined
        }

        // En aktiv send ejer streamen → stop enhver passiv follow først.
        setCompleted(null)
        followGen.current++
        followedRunRef.current = null
        followControl.current?.abort()
        followControl.current = null
        appendLocalMessage(local)
        persistedRunRef.current = null
        setApproval(null)
        setLastError(null)
        setStreamError(null)
        setReconnecting(false)
        updateState(initialStreamState())
        saetEjer(sessionId)
        const handlers = lavHandlers(config, sessionId, opts?.onVoiceAnswer ?
          text => { if (acknowledged) opts.onVoiceAnswer?.(text) } : undefined)
        const generation = sendGeneration.current
        // Render-ack: ét koordinator-liv pr. tur. Tilbuddet går uden om reduceren (privat, forbindelsesbundet).
        const ack = beginRenderAckTurn(config, sessionId)
        let acknowledged = false
        control.current = startStream(
          {
            config,
            sessionId,
            message,
            mode: opts?.mode ?? 'chat',
            voiceMode: opts?.voiceMode,
            thinkingMode: opts?.thinkingMode,
            approvalMode: opts?.approvalMode,
            model: opts?.model,
            providerChoice: opts?.providerChoice,
            researchMode: opts?.researchMode,
            attachmentIds: opts?.attachmentIds
          },
          { ...handlers,
            ...(ack ? { onRenderOffer: (offer: unknown) => ack.offer(offer) } : {}),
            onReconnecting: (n: number) => { handlers.onReconnecting?.(n); ack?.reconnect() },
            onComplete: () => {
              handlers.onComplete?.()
              endRenderAckTurn(ack)
              if (opts?.onVoiceAnswer && !acknowledged) opts.onRejected?.(new Error('Mangler kvittering fra Jarvis'))
            },
            onInterrupted: () => {
              handlers.onInterrupted?.()
              if (opts?.onVoiceAnswer && !acknowledged) opts.onRejected?.(new Error('Forbindelsen blev afbrudt'))
            },
            onRunId: (id) => { handlers.onRunId?.(id); if (generation === sendGeneration.current && id && id !== 'skipped' && !acknowledged) { acknowledged = true; opts?.onAccepted?.(id) } },
            onError: (error) => { handlers.onError?.(error); endRenderAckTurn(ack); if (!acknowledged) opts?.onRejected?.(error) },
          }
        )
      },
      stop: async (config) => {
        sendGeneration.current++
        const runId = control.current?.getRunId() ?? state.activeRunId
        control.current?.abort()
        persistAssistantSnapshot('interrupted')
        if (runId) {
          try {
            await cancelRun(config, runId)
          } catch {
            // Local interruption must win even if the server-side cancel request fails.
          }
        }
      },
      detachForBackground: () => {
        // IDEMPOTENT (16/9-2026). iOS fyrer active → inactive → background, og
        // begge matcher baggrunds-grenen. Andet kald saa `control.current` som
        // null, faldt tilbage til offset 0 og OVERSKREV det gemte maerke — saa
        // genoptagelsen spolede hele turen forfra. Er der allerede sluppet og
        // gemt, er der intet at goere.
        if (!control.current && baggrundRef.current) return
        sendGeneration.current++
        setCompleted(null)
        // GEM FOER NEDRIVNING. `abort()` saetter `closed = true` inde i
        // streamClient, saa dens egen offset-baserede reconnect springes over —
        // med vilje, for vi river ned frivilligt. Prisen er at vejen tilbage
        // skal kende run_id og offset, og begge dele lever kun i closuren.
        const runId = control.current?.getRunId() ?? stateRef.current.activeRunId
        const offset = control.current?.getOffset() ?? 0
        baggrundRef.current = runId ? { runId, offset } : null
        control.current?.abort()
        control.current = null
        setReconnecting(false)
        updateState((prev) => (
          prev.status === 'working'
            ? prev
            : { ...prev, status: 'working' }
        ))
      },
      genoptagKoerende: (config) => {
        // Modstykket til detachForBackground. Kontrakten paa den lovede at
        // "foreground sync/follow samler op igen" — det gjorde den aldrig for
        // et run der stadig KOERER: ved retur blev kun beskederne hentet, og
        // en tur midt i arbejdet saa doed ud indtil man lukkede appen helt.
        const gemt = baggrundRef.current
        if (!gemt || control.current) return false
        baggrundRef.current = null
        control.current = startStream(
          { config, sessionId: '', message: '', genoptag: { runId: gemt.runId, fromIdx: gemt.offset } },
          lavHandlers(config, ejerRef.current || undefined)
        )
        return true
      },
      restoreResearch: (snapshot) => {
        // Spec §9.3: statusfladen rekonstrueres FØR live follow tilkobles, så
        // et koldstartet run vises som aktivt uden at vente på næste event.
        updateState((prev) => ({
          ...prev,
          research: {
            runId: snapshot.runId,
            tier: snapshot.tier ?? 'inline',
            phase: snapshot.status,
            completedTasks: snapshot.completedTasks ?? 0,
            totalTasks: snapshot.totalTasks ?? 0,
            sources: snapshot.sources ?? 0,
            warning: snapshot.warning ?? '',
            quality: snapshot.quality ?? ''
          }
        }))
      },
      // KORTET FORSVINDER FØRST, KALDET BAGEFTER.
      //
      // `/chat/approvals/{id}/approve` hedder bogstaveligt «approve a pending
      // tool approval AND RUN IT» — den kører værktøjet og svarer først når
      // det er færdigt. Ventede vi på svaret før vi ryddede kortet (som før),
      // blev spørgsmålet stående i minutvis på noget der for længst var
      // besvaret. Bjørn: «hvis der er et approval card skal det forsvinde med
      // det samme uanset valg».
      //
      // Kaldet afventes STADIG — fejler det, skal man vide det. Men et kort
      // der bliver hængende er ikke en fejlbesked; det er en der ser ud som om
      // trykket ikke virkede.
      approve: async (config) => {
        const id = approval?.approvalId
        if (!id) return
        setApproval(null)
        try {
          await approveTool(config, id)
        } catch (err) {
          setLastError(err instanceof Error ? err.message : 'Kunne ikke godkende')
        }
      },
      deny: async (config) => {
        const id = approval?.approvalId
        if (!id) return
        setApproval(null)
        try {
          await denyTool(config, id)
        } catch (err) {
          setLastError(err instanceof Error ? err.message : 'Kunne ikke afvise')
        }
      },
      follow: (config, sessionId, runId) => {
        // Passiv: ALDRIG oven på en aktiv send (control.current != null ⟺ vi
        // sender selv → vores egen send-stream ER live-visningen). Dette er
        // værnet der forhindrer den dobbelt-render der knækkede follow før.
        if (control.current) return
        if (runId && persistedRunRef.current === runId) return
        if (followControl.current && runId && followedRunRef.current === runId) return
        setCompleted(null)
        followControl.current?.abort()
        followedRunRef.current = runId ?? null
        saetEjer(sessionId)
        const minFollow = ++followGen.current
        const erAktuel = () => followGen.current === minFollow
        let skip = false
        let followAck: RenderAckCoordinator | null = null
        followControl.current = followSession(config, sessionId, {
          onRenderOffer: (offer) => {
            if (!erAktuel() || skip) return
            if (!followAck) followAck = hentEllerOpretRenderAck(config, sessionId)
            followAck.offer(offer)
          },
          onRunId: (runId) => {
            if (!erAktuel()) return
            // Dedup: er dette run allerede persisteret (vores eget afsluttede,
            // eller set før), så er der intet nyt at vise live → drop follow.
            if (runId && persistedRunRef.current === runId) {
              skip = true
              followControl.current?.abort()
              followControl.current = null
            }
          },
          onEvent: (event) => {
            if (!erAktuel() || skip) return
            if (event.type === 'system_event' && event.kind === 'approval_request') {
              const eventSid = typeof event.payload.session_id === 'string' ? event.payload.session_id : ''
              setApproval({
                approvalId: String(event.payload.approval_id ?? ''),
                tool: String(event.payload.tool ?? ''),
                message: String(event.payload.message ?? 'Jarvis beder om tilladelse.'),
                detail:
                  typeof event.payload.detail === 'string' ? event.payload.detail : undefined,
                // 22/12-2026: serverens egen session_id vinder over fulgt session.
                sessionId: eventSid || sessionId || undefined
              })
            }
            updateState((prev) => streamReducer(prev, event))
            if (event.type === 'system_event' && (event.kind === 'relay_gap' || event.kind === 'projection_omitted')) {
              void select(config, sessionId, true).catch(() => undefined)
            }
            if (event.type === 'message_stop') { followAck?.finish(); persistAssistantSnapshot('done') }
          },
          // Follow der lukker uden svar er normalt (intet aktivt run) → tilbage til idle.
          onComplete: () => {
            if (!erAktuel()) return
            followControl.current = null
            followedRunRef.current = null
            if (!skip && stateRef.current.blocks.length === 0) {
              updateState((prev) => (prev.status === 'working' ? { ...prev, status: 'idle' } : prev))
            }
          },
          onReconcile: () => {
            if (!erAktuel()) return
            followControl.current = null
            followedRunRef.current = null
            void select(config, sessionId, true).catch(() => undefined)
          },
          onError: () => {
            if (!erAktuel()) return
            followControl.current = null
            followedRunRef.current = null
          }
        }, runId)
      },
      stopFollow: () => {
        followGen.current += 1
        followControl.current?.abort()
        followControl.current = null
        followedRunRef.current = null
      },
      ejerSession,
      forladSession: (sessionId) => {
        const ejer = ejerRef.current
        if (!ejer || ejer === sessionId) return
        sendGeneration.current++
        setCompleted(null)
        // Hegn sene callbacks fra den gamle follow (se followGen).
        followGen.current += 1
        followControl.current?.abort()
        followControl.current = null
        followedRunRef.current = null
        // Ogsaa en egen send: runnet koerer videre paa serveren. Vi river kun
        // den LOKALE forbindelse ned, praecis som ved baggrund.
        control.current?.abort()
        control.current = null
        baggrundRef.current = null
        setApproval(null)
        setReconnecting(false)
        updateState(initialStreamState())
        saetEjer(null)
      }
    }),
    [appendLocalMessage, approval, state, completed, lastError, streamError, reconnecting, ejerSession]
  )

  return <StreamContext.Provider value={value}>{children}</StreamContext.Provider>
}

export function useStream(): StreamContextValue {
  const ctx = useContext(StreamContext)

  if (!ctx) {
    throw new Error('useStream must be used within StreamProvider')
  }

  return ctx
}
