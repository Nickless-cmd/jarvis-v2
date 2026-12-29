import { AnswerEvidence } from './AnswerEvidence'
import { memo, useEffect, useRef } from 'react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { useSurfaceControlsReveal } from './SurfaceDisplayControls'
import { MessageActions } from './MessageActions'
import { MessageReaction } from './MessageReaction'
import { ArtifactAffordance } from './ArtifactAffordance'
import { detectArtifacts } from '../../lib/artifacts'
import { blocksToPlainText } from '../../lib/formatTime'
import { Kilder } from './Kilder'
import { hasPasteReference, splitPasteSegments } from '../../lib/pasteSegments'
import { PasteReferenceChip } from './PasteReferenceChip'
import { apiFetch, type ApiConfig } from '../../lib/api'
import { InlineErrorBoundary } from '../ErrorBoundary'
import { denseBlocks } from '../../lib/blockHelpers'
import { KlikbartBillede } from './BilledLightbox'
import { AttachmentBlock } from './AttachmentBlock'
import { EditedFilesCard } from './EditedFilesCard'
import { maalteRedigeringer, redigeredeDiffPar, redigeredeFiler } from '../../lib/redigeredeFiler'
import { visAendring } from '../../lib/aendringsFokus'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { StreamStatus } from '../../lib/streamReducer'
import { fadeMsForRate, delayMsForFade } from '../../lib/paceFade'
import type { MessageVote } from '../../lib/feedbackApi'

/** Besked-række med locked boble-layout: bruger højre (boble), Jarvis venstre
 *  (avatar + tekst, ingen boble). Density videregives til rich-blocks.
 *
 *  memo: afsluttede beskeder har stabile props → re-renderer IKKE når
 *  StreamContext tikker (elapsed-timer hver 500ms). Det er det der gør lange
 *  samtaler tunge — uden memo highlighter hver CodeBlock forfra 2×/sekund. */
function MessageRowImpl({
  role,
  blocks: rawBlocks,
  presentation = 'code',
  status,
  workingStep,
  workingStepRunde,
  runId,
  turStart,
  turId,
  turSlut,
  varighedSekunder,
  elapsedMs,
  tokens,
  onWorkExpanded,
  paceFinalAnswer,
  flushFinalAnswer,
  onAnswerPaced,
  density,
  streaming,
  finalAnswerStarted = false,
  arbejdeEfterSvar = false,
  rundeEtiketter,
  tankeResumeer,
  createdAt,
  onResend,
  config,
  pinned,
  onTogglePin,
  onRewind,
  beskedId,
  sessionId,
  canUndo,
  vote,
  onVote,
  reaction,
  onReaction,
}: {
  role: 'user' | 'assistant'
  blocks: ContentBlock[]
  presentation?: 'chat' | 'code'
  status?: StreamStatus
  workingStep?: string | null
  workingStepRunde?: string | null
  runId?: string | null
  /** Turens starttid (ms epoch) — uret i turhovedet måler turen. */
  turStart?: number | null
  /** Turens logiske identitet — pacing-nøglen. Stabil gennem hele turen,
   *  uanset follow-up-runs, reconnect og nye `message_start`-frames. */
  turId?: string | null
  /** Turens sluttid (ms epoch) — uret fryser her og bliver stående. */
  turSlut?: number | null
  /** Turens varighed udledt af transskriptet (persisterede ture). */
  varighedSekunder?: number | null
  /** Hele den aktive turs forløbne tid; code-rækken viser den ved den aktive runde. */
  elapsedMs?: number
  /** Turens levende output-token-tal i både Chat og Code. */
  tokens?: number
  onWorkExpanded?: () => void
  paceFinalAnswer?: boolean
  flushFinalAnswer?: boolean
  onAnswerPaced?: () => void
  density: 'compact' | 'full'
  streaming: boolean
  /** Bekræftet slutsvar fra serveren; folder arbejdet mens teksten stadig kommer. */
  finalAnswerStarted?: boolean
  /**
   * Der er kommet arbejde EFTER svar-låsen (et nyt run i samme tur). Hovedet
   * skal folde ud igen, så rundens tekst er synlig mens den kører — uden at
   * det låste svar rives op. Se `StreamState.arbejdeEfterSvar`.
   */
  arbejdeEfterSvar?: boolean
  /**
   * Rundens overskrift slået op på tool-id — «Rettede fejl i login».
   * Udeladt = ingen overskrifter; tråden ser ud som før.
   */
  rundeEtiketter?: Record<string, string>
  /** Live tænke-resuméer (visningen «thinking»). */
  tankeResumeer?: Record<string, string>
  createdAt?: string
  /** Kun bruger-beskeder: send samme tekst igen (sparer copy-paste). */
  onResend?: (text: string) => void
  /** Til lazy paste-reference-udfoldning (GET /paste/{id}). Uden config vises chip kompakt. */
  config?: ApiConfig
  /** Om beskeden er fastgjort, og hvordan man slår det til/fra. Udeladt =
   *  ingen pin-knap; se `MessageActions`. */
  pinned?: boolean
  onTogglePin?: () => void
  /** Kun bruger-beskeder: spol tilbage hertil (Claude Desktop §8). */
  onRewind?: () => void
  /** Beskedens id — så et afkortet værktøjs-resultat kan hentes ved udfoldning. */
  beskedId?: string
  /** Filfortrydelse er kun til ejeren og kun for gemte beskeder. */
  sessionId?: string | null
  canUndo?: boolean
  /** Kun assistent-svar: brugerens gemte stemme fra serveren. */
  vote?: MessageVote | null
  /** Kun assistent-svar: stabil callback til at stemme op/ned på `beskedId`. */
  onVote?: (messageId: string, vote: MessageVote) => Promise<boolean> | boolean | void
  /** Aktuel brugerreaktion; den samme badgeplacering bruges på begge afsendere. */
  reaction?: string
  onReaction?: (messageId: string, reaction: string) => Promise<boolean> | boolean | void
}) {
  // denseBlocks ÉN gang ved indgangen: state.blocks/content kan være SPARSOMT
  // (foldede tool_result-content-blok-indices → undefined-huller). ALLE nedstrøms-
  // iteratorer (user-map, images, BlocksRenderer, detectArtifacts, blocksToPlainText)
  // tilgår b.type → et hul crashede render ved svar-slut, uden om per-besked-hegnet
  // (Bjørn 10. jul, 2. crash). Densificér her → alle downstream er hul-frie.
  // FOER det tidlige return for bruger-grenen. Et hook efter et betinget
  // return braekker hele visningen, og hverken tsc eller testene ser det
  // (maalt tidligere i dette repo).
  const { touchVisible, touchHandlers } = useSurfaceControlsReveal()
  const blocks = denseBlocks(rawBlocks)
  const pacing = paceFinalAnswer ?? (presentation === 'code' && !!onAnswerPaced && !streaming)
  const awaitingAnswer = useRef(false)
  useEffect(() => {
    if (streaming || pacing) awaitingAnswer.current = true
    else awaitingAnswer.current = false
  }, [streaming, pacing])
  // ── Ord-animationen følger pacerens tempo (23/11-2026) ──────────────────
  //
  // Bjørn: «ord for ord animationen køre så hurtigt det næsten virker
  // klumperne». Et FAST fade-tal kan ikke være rigtigt samtidig med at
  // paceren skifter tempo: ved 48 tegn/s ankommer et ord hver ~125 ms, ved
  // 600 hver ~10 ms — og så er der 12 ord i accent samtidigt med en fast
  // fade på 120 ms.
  //
  // Ratten skrives derfor på DOM'en i en frame-løkke, ikke i React-state:
  // den ændrer sig næsten hvert frame, og et state ville re-rendre rækken 60
  // gange i sekundet (samme grund som `vaerdiLager.ts` findes). CSS arver
  // variablen ned til hvert ord; se `paceFade.ts`.
  const paceRef = useRef(0)
  const wrapRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!streaming) return
    let raf = 0
    let sidstFade = -1
    const tick = () => {
      const el = wrapRef.current
      const rate = paceRef.current
      if (el && rate > 0) {
        const fade = Math.round(fadeMsForRate(rate))
        if (fade !== sidstFade) {
          sidstFade = fade
          el.style.setProperty('--pace-fade-ms', `${fade}ms`)
          el.style.setProperty('--pace-delay-ms', `${Math.round(delayMsForFade(fade))}ms`)
        }
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [streaming])
  if (role === 'user') {
    const text = blocks.map((b) => (b.type === 'text' ? b.text : '')).join('')
    const images = blocks.filter((b): b is Extract<ContentBlock, { type: 'image' }> => b.type === 'image')
    return (
      <div className="msg-user-wrap" data-actions-visible={touchVisible || undefined} {...touchHandlers}>
        <div className="msg-user-content">
        {images.length > 0 && (
          <div className="msg-user-images">
            {/* Bruger-egne billeder. To slags kilder, og de skal håndteres hver
                for sig — samme forgrening som `BlocksRenderer` bruger for
                Jarvis' billeder:
                  - LIVE/optimistisk: en blob-URL fra composeren → tegnes straks
                  - PERSISTERET: kun en REFERENCE (`attachment_id`) → hentes med
                    token gennem `AttachmentBlock`, fordi `/attachments/...`
                    svarer 401 uden `Authorization`.
                Uden forgreningen stod der `src=''` for alt der kom fra serveren:
                ens egen upload var synlig som preview og forsvandt i samme
                øjeblik serveren overtog beskeden (målt 27/9-2026). Sanitering er
                fortsat forbeholdt Jarvis' (utrusted) indhold — begge veje her er
                brugerens EGNE filer. */}
            {images.map((img, i) => (
              img.src
                ? <KlikbartBillede key={i} src={img.src} alt={img.alt ?? ''} />
                : <AttachmentBlock key={i} block={{ ...img, type: 'image' }} />
            ))}
          </div>
        )}
        {text && (
          hasPasteReference(text)
            ? (
              <div className="bubble">
                {splitPasteSegments(text).map((seg, i) =>
                  seg.kind === 'text'
                    ? <span key={i}>{seg.text}</span>
                    : <PasteReferenceChip key={i} pasteId={seg.pasteId} lineCount={seg.lineCount} config={config} />,
                )}
              </div>
            )
            : <div className="bubble">{text}</div>
        )}
        {reaction && <MessageReaction key={reaction} reaction={reaction} />}
        </div>
        {!streaming && (
          <MessageActions
            text={text}
            createdAt={createdAt}
            onResend={onResend && text ? () => onResend(text) : undefined}
            pinned={pinned}
            onTogglePin={onTogglePin}
            onRewind={onRewind}
          />
        )}
      </div>
    )
  }
  // Hele beskedens tool-kald er tilgængelige her. Rækkevisningen sender kun
  // slutteksten til BlocksRenderer, så et kort dér missede alle redigeringer.
  const redigerede = !streaming ? redigeredeFiler(blocks) : []
  return (
    <div className="msg-jarvis-wrap" ref={wrapRef} data-actions-visible={touchVisible || undefined} {...touchHandlers}>
      <article className="msg-jarvis">
        <div className="jarvis-body">
          {/* Per-besked-hegn: en render-throw i ÉN besked (fx en degenereret
              tool-blok under streaming) isoleres i stedet for at nuke hele appen
              til sort skærm. Fejlen logges (localStorage jarvis-desk:lastCrash). */}
          <InlineErrorBoundary label="assistant-blocks">
            <ChatFlowPresentation codeMode={presentation === 'code'} blocks={blocks} density={density}
              streaming={streaming} status={status ?? (streaming ? 'working' : 'done')}
              finalAnswerStarted={finalAnswerStarted} arbejdeEfterSvar={arbejdeEfterSvar} workingStep={workingStep}
              runId={runId} turStart={turStart} turId={turId} turSlut={turSlut} workingStepRunde={workingStepRunde}
              varighedSekunder={varighedSekunder ?? (elapsedMs != null ? Math.floor(elapsedMs / 1000) : undefined)}
              rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer} tokens={tokens}
              beskedId={beskedId} config={config} onWorkExpanded={onWorkExpanded} sessionId={sessionId}
              paceFinalAnswer={pacing}
              flushFinalAnswer={flushFinalAnswer} onAnswerPaced={onAnswerPaced} rateRef={paceRef} />
            {/* 25/10-2026 (Bjørn): «Åbn visible_runs.py» stod under hvert svar i
                chat mode. Detektionen er rigtig — artifacts.ts regel 3 bygger
                file-artifacts af FAKTISKE tool_use-kald — men i en samtale står
                svaret lige der, og knappen hører til maskinrummet. `presentation`
                fandtes allerede og blev brugt til transskriptet ovenfor; badgen
                var det eneste sted den ikke blev brugt. */}
            {!streaming && !pacing && presentation !== 'chat' && detectArtifacts(blocks).map((a, i) => (
              <ArtifactAffordance key={`${a.kind}-${i}`} artifact={a} />
            ))}
          </InlineErrorBoundary>
        </div>
        <MessageReaction reaction={reaction} />
      </article>
      {/* 25/10-2026 (Bjørn), to ting med samme rod:
          1. «Redigerede N filer» hører til maskinrummet — i en samtale står
             svaret lige der, og filkortet er arbejde, ikke svar. Gated på
             `presentation`, som artifact-badgen ovenfor.
          2. Begge felter blev vist FØR pacen var færdig. Gaten var `!streaming`,
             men `streaming` bliver falsk når SSE'en er done — ikke når teksten
             er rullet ind. Mellem de to tidspunkter stod felterne færdige under
             en tekst der stadig skrev sig. `paceFinalAnswer` er sand mens
             pacingen kører og falsk når `onAnswerPaced` har meldt færdig, så
             den er den rigtige betingelse: de ruller ind MED pacen. */}
      {!streaming && !pacing && presentation !== 'chat'
        && <EditedFilesCard filer={redigerede} tal={maalteRedigeringer(blocks)}
          diffs={redigeredeDiffPar(blocks)} onAabn={visAendring}
          onFortryd={canUndo && config && sessionId && beskedId
            ? () => apiFetch<{ status: string; files?: number; error?: string }>(config,
                `/workbench/messages/${encodeURIComponent(beskedId)}/undo`,
                { method: 'POST', body: { session_id: sessionId }, retries: 0 })
            : undefined} />}
      {/* Kilderne står tættest på teksten: «hvor ved du det fra?».
          «Forløb»-linjen under dem er slået fra (Bjørn 17/9-2026) — runde-,
          tanke- og skill-linjerne i selve beskeden siger det samme. */}
      {!streaming && !pacing && <Kilder blocks={blocks} />}
      {!streaming && !pacing && sessionId && beskedId && (!status || status === 'done') &&
        <AnswerEvidence key={JSON.stringify([sessionId, beskedId, runId])} blocks={blocks} fresh={awaitingAnswer.current} />}
      {!streaming && !pacing && (
        <MessageActions
          text={blocksToPlainText(blocks)}
          createdAt={createdAt}
          pinned={pinned}
          onTogglePin={onTogglePin}
          reaction={reaction}
          onReaction={onReaction && beskedId ? value => onReaction(beskedId, value) : undefined}
          vote={vote}
          onVote={onVote && beskedId ? (ny) => onVote(beskedId, ny) : undefined}
        />
      )}
    </div>
  )
}

export const MessageRow = memo(MessageRowImpl)
