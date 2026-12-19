import { RegisteredPresentations } from './RegisteredPresentations'
import { memo, useEffect, useRef } from 'react'
import type { ContentBlock } from '../../lib/sseProtocol'
import { BlocksRenderer } from './BlocksRenderer'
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
import { RaekkeTranskript } from './RaekkeTranskript'
import { useRaekkevisning } from '../../lib/visningsPref'
import { EditedFilesCard } from './EditedFilesCard'
import { maalteRedigeringer, redigeredeDiffPar, redigeredeFiler } from '../../lib/redigeredeFiler'
import { visAendring } from '../../lib/aendringsFokus'
import { usePacedBlocksH80 } from '../../lib/usePacedBlocksH80'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import { usePaceMode } from '../../lib/streamPacing'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import { SurfaceIdentities } from './SurfaceIdentities'
import type { StreamStatus } from '../../lib/streamReducer'
import type { ActiveChatFlowMode } from '../../lib/chatFlowApi'
import { usePacingWorkLine } from '../../lib/usePacingWorkLine'
import { codeVisibleBlocks, codeAnswerStarted } from '../../lib/codeTurnPresentation'
import { fadeMsForRate, delayMsForFade } from '../../lib/paceFade'
import type { MessageVote } from '../../lib/feedbackApi'
import { FladeApiContext, FladeKontrolContext, FladePraesentationContext } from './NativeRichBlock'

function CodeAssistantTranscript({ blocks, density, streaming, status, finalAnswerStarted, arbejdeEfterSvar, beskedId, sessionId, config,
  rundeEtiketter, tankeResumeer, raekker, elapsedMs, tokens, varighedSekunder, runId, turId, onPaced, workingStep, workingStepRunde, rateUd }: {
  workingStep?: string | null
  workingStepRunde?: string | null
  /** Pacerens øjeblikkelige rate skrives her hvert frame — se `paceFade.ts`. */
  rateUd?: { current: number }
  blocks: ContentBlock[]
  density: 'compact' | 'full'
  streaming: boolean
  status: StreamStatus
  finalAnswerStarted: boolean
  /** Der er kommet arbejde efter svar-låsen; runderne vises uden for hovedet. */
  arbejdeEfterSvar?: boolean
  beskedId?: string
  sessionId?: string | null
  config?: ApiConfig
  rundeEtiketter?: Record<string, string>
  tankeResumeer?: Record<string, string>
  raekker: boolean
  elapsedMs?: number
  tokens?: number
  varighedSekunder?: number | null
  /** Kørslens id — pacing-cursoren nøgles på det, så to beskeder ikke deler ur. */
  runId?: string | null
  turId?: string | null
  /** Kaldes når pacingen har indhentet hele teksten (se `pacingFaerdig`). */
  onPaced?: () => void
}) {
  // En hængende eller genoprettende transport er stadig uafklaret. Behold
  // Code-transskriptets live-fold indtil runtime enten starter svaret eller
  // leverer en afsluttende status.
  const awaitingTransport = (status === 'hung' || status === 'reconnecting') && !finalAnswerStarted
  const presentationStreaming = streaming || awaitingTransport
  // ── To ure, ét valg (19/10-2026) ────────────────────────────────────────
  //
  // Begge hooks KALDES ubetinget — hooks-reglen forbyder en betinget call. Men
  // kun det valgte lag er AKTIVT: `live` er false for det andet, og så starter
  // hverken dets interval eller dets frame-løkke. En ubetinget call er derfor
  // ikke det samme som to kørende ure.
  //
  // Nøglen er `runId` og ikke kun beskedens id: cursoren ligger i hookets
  // state under `${runId}:chat-text`, og uden et unikt id pr. kørsel ville
  // alle levende beskeder dele ét ur og hoppe mellem hinanden. Persisterede
  // beskeder er inaktive (streaming=false → `harVaeretLive` er falsk), så de
  // rører aldrig cursoren; `beskedId` er kun faldback for en levende besked
  // der endnu ikke har fået sit run-id.
  const paceMode = usePaceMode()
  const jaevn = paceMode === 'chat'
  const chatPaced = useChatPacedBlocks(blocks, {
    live: streaming && jaevn,
    finalAnswerStarted,
    // Også arbejdets narration paces — samme kurve som Chat Mode. Se
    // `streamPacing.ts`: forskellen mellem de to lag er kurven, ikke træet.
    paceAllText: streaming && jaevn,
    runId: turId ?? runId ?? beskedId ?? null,
    rateRef: rateUd,
  })
  const codePaced = usePacedBlocksH80(blocks, streaming && !jaevn, rateUd)
  const paced = jaevn ? chatPaced : codePaced
  const visible = codeVisibleBlocks(blocks, paced)
  const shownAnswerStarted = codeAnswerStarted(visible)
  // ── Hvornår er pacingen FÆRDIG? (målt 20/10-2026) ────────────────────────
  //
  // Code mode holdt før kun den levende række på skærmen mens `status` var
  // `working`. Ved `done` blev den revet ned, og den persisterede række lagt
  // ind med HELE svaret i samme frame — så pacen rullede et par linjer og
  // derefter landede resten i ét hug (Bjørn: «bang så lander hele svaret»).
  //
  // Paceren selv er uskyldig: den fortsætter efter `message_stop` via
  // `harVaeretLive`. Det var VISNINGEN der blev skiftet ud midt i kurven.
  // Chat-laget har længe haft `onAnswerPaced`; nu melder code-grenen også.
  const alleTekst = blocks.flatMap((b) => (b?.type === 'text' ? [b.text] : [])).join('')
  const vistTekst = paced.flatMap((b) => (b?.type === 'text' ? [b.text] : [])).join('')
  const pacingFaerdig = alleTekst.length > 0 && vistTekst === alleTekst
  // ── Ruller svaret stadig? (målt 20/11-2026) ──────────────────────────────
  //
  // `finalAnswerStarted` svarede paa «er svaret BEGYNDT», men code-modens fold
  // brugte det som «er svaret FÆRDIGT». Det er to forskellige tidspunkter: i
  // samme frame som det første delta lander, lukkede folden, hovedet dukkede
  // op — og `paced` stod stadig paa nul tegn. Bjørn: «retter det folder og saa
  // tom skærm og saa dumper den det hele ind».
  //
  // Sand fra turen starter til det SIDSTE tegn er vist, ogsaa efter
  // `message_stop` hvor paceren indhenter resten. Falsk for en persisteret
  // besked (alt er vist fra start) og for en tur uden tekst.
  const svarRuller = presentationStreaming || (alleTekst.length > 0 && !pacingFaerdig)
  // ── Er der stadig tekst UNDER ANKOMST? (målt 28/11-2026) ─────────────────
  //
  // `pacingFaerdig` betyder «paceren har indhentet alt MODTAGET indtil nu» —
  // ikke «syntesen er færdig». En syntese ankommer som deltas, så paceren
  // indhenter i pausen mellem to af dem, og gaten faldt i det vindue.
  // Målt i Chromium gennem en delta-ankomst: gaten slap ved 120 ms, og
  // `usePacingWorkLine` nulstiller til synlig ved HVERT skift — så 420 ms-
  // tærsklen nåede aldrig at fyre, og rundelinjen stod fuldt synlig (o=1.00)
  // gennem resten af syntesen. Det er Bjørns «Committer bliver synlig, inden
  // den foregående syntese er færdigpacet».
  //
  // Så længe den SIDSTE blok er tekst, kan der komme flere deltas til netop
  // den blok. Syntesen er først færdig når en anden bloktype følger efter den,
  // eller turen slutter. Det er strukturel læsning af blokkene — ikke et delay.
  // Arbejdslinjen viger for synteser efter svarstart. En 420 ms tærskel gør at
  // korte synteser aldrig får arbejdslinjen til at blinke.
  //
  // Gaten er PACERENS EGEN TILSTAND — ikke om der ankommer tekst.
  //
  // MÅLT 28/11-2026: her stod også `tekstAnkommer` («den sidste blok er
  // tekst»), indført for at holde linjen skjult mens deltas landede. Den
  // gjorde gaten for konservativ: linjen blev først synlig når en ANDEN
  // bloktype fulgte efter syntesen — altså når næste runde begyndte, ikke når
  // pacen var slut. Bjørns kontrakt er «fade ind når pacen er slut».
  // Stabiliteten hører i `usePacingWorkLine`, som nu kræver et VEDVARENDE
  // skift før den viser linjen — ikke i denne gate.
  // ── Er en syntese i arbejde? (målt 28/11-2026, skærpet 01/12-2026) ─────
  //
  // Bjørns kontrakt er LIVSCYKLUSSEN, ikke et ur: linjen viger mens syntesen
  // skrives og vender tilbage når den er færdigpræsenteret.
  //
  // Signalet er STRUKTURELT og kræver ingen pacer: den nyeste blok er TEKST
  // MED INDHOLD under streaming. Det er præcis «denne rundes syntese er
  // begyndt».
  //
  // TO målefejl rettet 01/12-2026 (målt i Chromium, `maal-samlet.mjs code`,
  // F2/F2b var røde):
  //   · `sidsteErTekst` var sand ogsaa for en TOM tekstblok — en signal-blok
  //     uden indhold fik derfor linjen til at fade FØR syntesen skrev sig.
  //     Indhold er nu et krav.
  //   · `pacingMangler` («paceren er bagud») var med som alternativ. Den er
  //     sand i PAUSEN mellem en færdig runde og næste syntese, naar en
  //     TIDLIGERE syntese stadig pacer — og fik linjen til at forlade runden
  //     for tidligt (Bjørn 01/12-2026: «den aktive forlader for hurtigt —
  //     for lang tid inden syntesen starter»). Den er fjernet: en runde der
  //     er mekanisk færdig men endnu ikke har faaet sin syntese, holder sin
  //     aktive linje indtil syntesens første indhold ankommer.
  // Læst fra den VISTE liste, ikke kilden (Bjørn 9/12-2026). `visible` er
  // pacerens cursor projiceret gennem `codeVisibleBlocks` — det der faktisk
  // står på skærmen. Læste vi `blocks`, var gaten sand i samme frame som
  // serveren leverede syntesen, længe før det første tegn var malet, og den
  // aktive rundelinje forlod runden for tidligt.
  const sidsteBlok = visible[visible.length - 1]
  const sidsteErTekst = sidsteBlok?.type === 'text' && sidsteBlok.text.trim().length > 0
  const synteseSkrives = presentationStreaming && sidsteErTekst
  const skjulAktivRunde = usePacingWorkLine(synteseSkrives)
  const onPacedRef = useRef(onPaced)
  onPacedRef.current = onPaced
  // ── Overdragelsen afhænger af PACEN, ikke af foldens varighed ──────────
  //
  // Her stod `hasLateWork ? CODE_FOLD_MS + 50 : 0`: når der var arbejde efter
  // slutsvaret, ventede overdragelsen på at fold-animationen var færdig. Det
  // er to ure for to forskellige begivenheder, og animationens ur må ikke
  // styre overdragelsens (Bjørn 9/12-2026).
  //
  // Signalet er `pacingFaerdig` — pacerens cursor har indhentet kilden. Det er
  // et semantisk faktum: der er ikke mere tekst at rulle ud. Overdragelsen
  // ligger stadig EFTER strømmen og EFTER pacen; den er ikke fremrykket.
  useEffect(() => {
    // Kun EFTER strømmen er slut: undervejs indhenter paceren kilden hele
    // tiden, og et signal dér ville melde «færdig» midt i turen.
    if (presentationStreaming || !pacingFaerdig) return
    onPacedRef.current?.()
  }, [presentationStreaming, streaming, pacingFaerdig])
  return <FladeKontrolContext.Provider value>
    <FladeApiContext.Provider value={config}>
      <FladePraesentationContext.Provider value={{ sessionId: sessionId ?? '', beskedId: beskedId ?? '', instans: '' }}>
  {raekker
    ? <RaekkeTranskript blocks={visible} runtimeBlokke={blocks} streaming={presentationStreaming} finalAnswerStarted={shownAnswerStarted}
        svarRuller={svarRuller}
        arbejdeEfterSvar={arbejdeEfterSvar}
        beskedId={beskedId} runId={runId} turId={turId} config={config} rundeEtiketter={rundeEtiketter}
        elapsedMs={elapsedMs} tokens={tokens} varighedSekunder={varighedSekunder}
        skjulAktivRunde={skjulAktivRunde} workingStep={workingStep} workingStepRunde={workingStepRunde} />
    : <BlocksRenderer blocks={paced} density={density} streaming={presentationStreaming} hale={svarRuller} bevarBlokke
        rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer}
        beskedId={beskedId} config={config} />}
      </FladePraesentationContext.Provider>
    </FladeApiContext.Provider>
  </FladeKontrolContext.Provider>
}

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
  chatMode = 'living',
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
  chatMode?: ActiveChatFlowMode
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
  const raekker = useRaekkevisning()
  const blocks = denseBlocks(rawBlocks)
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
      <div className="msg-user-wrap">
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
        {reaction && <MessageReaction reaction={reaction} />}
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
    <div className="msg-jarvis-wrap" ref={wrapRef}>
      <article className="msg-jarvis">
        <div className="jarvis-body">
          {/* Per-besked-hegn: en render-throw i ÉN besked (fx en degenereret
              tool-blok under streaming) isoleres i stedet for at nuke hele appen
              til sort skærm. Fejlen logges (localStorage jarvis-desk:lastCrash). */}
          <InlineErrorBoundary label="assistant-blocks">
            {/* Raekkevisning bag en knap (Bjoern 22/9-2026). KUN transskriptet
                skiftes — fejlhegn, artefakter, kilder og handlinger er de samme,
                og composer/liveness/save-rail roeres ikke. */}
            {presentation === 'chat'
              ? <ChatFlowPresentation blocks={blocks} mode={chatMode} density={density}
                  streaming={streaming} status={status ?? (streaming ? 'working' : 'done')}
                  finalAnswerStarted={finalAnswerStarted} arbejdeEfterSvar={arbejdeEfterSvar} workingStep={workingStep}
                  runId={runId} turStart={turStart} turId={turId} turSlut={turSlut} varighedSekunder={varighedSekunder} rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer}
                  tokens={tokens}
                  beskedId={beskedId} config={config} onWorkExpanded={onWorkExpanded}
                  sessionId={sessionId}
                  paceFinalAnswer={paceFinalAnswer} flushFinalAnswer={flushFinalAnswer}
                  onAnswerPaced={onAnswerPaced} />
              : <><RegisteredPresentations blocks={blocks} /><CodeAssistantTranscript key={turId ?? runId ?? beskedId} turId={turId} blocks={blocks.filter((b) => !(b.type === 'tool_use' && b.registeredPresentation))} density={density} streaming={streaming}
                  status={status ?? (streaming ? 'working' : 'done')} onPaced={onAnswerPaced}
                  finalAnswerStarted={finalAnswerStarted} arbejdeEfterSvar={arbejdeEfterSvar} beskedId={beskedId} sessionId={sessionId} config={config}
                  rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer} raekker={raekker}
                  runId={runId} workingStep={workingStep} workingStepRunde={workingStepRunde} rateUd={paceRef}
                  elapsedMs={elapsedMs} tokens={tokens} varighedSekunder={varighedSekunder} /></>}
            {config && sessionId && runId && !streaming && blocks.some(block => block.type === 'text' && block.text.includes('jarvis-ui'))
              ? <SurfaceIdentities key={`${sessionId}:${runId}`} config={config} sessionId={sessionId} runId={runId} /> : null}
            {/* 25/10-2026 (Bjørn): «Åbn visible_runs.py» stod under hvert svar i
                chat mode. Detektionen er rigtig — artifacts.ts regel 3 bygger
                file-artifacts af FAKTISKE tool_use-kald — men i en samtale står
                svaret lige der, og knappen hører til maskinrummet. `presentation`
                fandtes allerede og blev brugt til transskriptet ovenfor; badgen
                var det eneste sted den ikke blev brugt. */}
            {!streaming && presentation !== 'chat' && detectArtifacts(blocks).map((a, i) => (
              <ArtifactAffordance key={`${a.kind}-${i}`} artifact={a} />
            ))}
          </InlineErrorBoundary>
        </div>
        {!streaming && <MessageReaction reaction={reaction}
          onChange={onReaction && beskedId ? (value) => onReaction(beskedId, value) : undefined} />}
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
      {!streaming && !paceFinalAnswer && presentation !== 'chat'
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
      {!streaming && !paceFinalAnswer && <Kilder blocks={blocks} />}
      {!streaming && (
        <MessageActions
          text={blocksToPlainText(blocks)}
          createdAt={createdAt}
          pinned={pinned}
          onTogglePin={onTogglePin}
          vote={vote}
          onVote={onVote && beskedId ? (ny) => onVote(beskedId, ny) : undefined}
        />
      )}
    </div>
  )
}

export const MessageRow = memo(MessageRowImpl)
