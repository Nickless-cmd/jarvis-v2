import { Fragment, useEffect, useMemo, useRef } from 'react'
import type { ApiConfig } from '../../lib/api'
import { deriveChatFlow } from '../../lib/chatFlowModel'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { StreamStatus } from '../../lib/streamReducer'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import { useFoldHukommelse } from '../../lib/foldHukommelse'
import { useTurSekunder } from '../../lib/turTid'
import { usePacingWorkLine } from '../../lib/usePacingWorkLine'
import '../../styles/chat-flow.css'
import { Arbejdsforloeb } from './Arbejdsforloeb'
import { useFoldPosition } from './useFoldPosition'
import { codeVisibleBlocks } from '../../lib/codeTurnPresentation'
import { placePublishedSurfaces, projectRounds } from '../../lib/roundPresentation'
import { BlocksRenderer, afslutForladteKald, etiketterFraBlokke } from './BlocksRenderer'
import { BilledArbejdeAnimation, levendeBilledArbejde } from './ImageGeneration'
import { RegisteredPresentations } from './RegisteredPresentations'
import { JarvisRing } from '../shell/JarvisRing'
import { SynteseLinje } from './LabelSkift'
import { TitelCrossfade, TurHoved } from './TurHoved'
import { FladeApiContext, FladeKontrolContext, FladePraesentationContext } from './NativeRichBlock'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import { udførDeferredTool } from '../../lib/fladeHandling'
import { RullendeTokens } from '../feedback/RullendeTal'

export interface ChatFlowPresentationProps {
  blocks: ContentBlock[]
  density: 'compact' | 'full'
  streaming: boolean
  status: StreamStatus
  finalAnswerStarted: boolean
  /**
   * Der er kommet arbejde EFTER svar-låsen (et nyt run i samme tur). Hovedet
   * skal folde ud igen, så rundens tekst er synlig mens den kører — uden at
   * det låste svar rives op. Se `StreamState.arbejdeEfterSvar`.
   */
  arbejdeEfterSvar?: boolean
  runId?: string | null
  /** Turens starttid (ms epoch) — uret måler turen, ikke komponentens montering. */
  turStart?: number | null
  /**
   * TURENS LOGISKE IDENTITET — pacing-nøglen.
   *
   * Adskilt fra `turStart` 26/11-2026. `turStart` er TID og kan sættes på ny
   * af en frame der hører til samme tur; `turId` er IDENTITET og kan ikke.
   * Så længe nøglen var `tur-${turStart}`, nulstillede enhver sådan frame
   * pacens cursor — og folden kunne derfor aldrig blive irrelevant for pacen.
   *
   * `null` = persisteret tur uden stream-tilstand; så bruges `runId` som før.
   */
  turId?: string | null
  /** Turens sluttid (ms epoch) — uret fryser her og bliver stående efter turen. */
  turSlut?: number | null
  /** Turens varighed udledt af transskriptet. Bruges på persisterede ture, hvor
   *  stream-tilstanden (og dermed `turStart`/`turSlut`) ikke findes længere. */
  varighedSekunder?: number | null
  /** Levende output-token-estimat; erstattes af providerens slutmåling. */
  tokens?: number
  workingStep?: string | null
  workingStepRunde?: string | null
  rundeEtiketter?: Record<string, string>
  tankeResumeer?: Record<string, string>
  beskedId?: string
  sessionId?: string | null
  config?: ApiConfig
  onWorkExpanded?: () => void
  /** Hold slutsvarets visuelle pacing i live efter message_stop, indtil den
   *  persisterede besked kan overtage uden et dump. */
  paceFinalAnswer?: boolean
  /** Eksplicit nødudgang: vis hele den modtagne tekst NU og forbigå paceren.
   *  Bruges IKKE ved `done` — serverens stream-slut, pacerens slut og den
   *  sidste ordanimations slut er tre forskellige hændelser, og `done` alene
   *  må ikke give et visuelt dump (side-f9ab36ac9d). Rækken holdes live af
   *  `paceFinalAnswer` til `onAnswerPaced`. Kun til situationer hvor
   *  øjeblikkelig visning er påkrævet (fx afbrudt tur der skal vise alt). */
  flushFinalAnswer?: boolean
  onAnswerPaced?: () => void
  rateRef?: { current: number }
}

/**
 * Render one logical answer as one Markdown document.
 *
 * The stream protocol may split a single word across text blocks when an
 * autonomous/follow run crosses a round boundary (for example `L` +
 * `ukket`). The pacing layer already treats all answer text as one continuous
 * target. Keeping the transport blocks separate here would nevertheless make
 * BlocksRenderer create one Markdown paragraph per block, inserting a visual
 * line break that was never present in the text.
 *
 * This is deliberately presentation-only: the original blocks still drive
 * pacing, phases and work/final classification unchanged.
 */
/** Placeringsmarkøren `⟦flade:<id>⟧` — se `_monter_paa_plads` server-side. */
const PLADS_MARKOER = /⟦flade:[A-Za-z0-9_.:-]{1,128}⟧/g

function udenPladsMarkoer(text: string): string {
  return text.replace(PLADS_MARKOER, '')
}

export function ChatFlowPresentation({
  blocks,
  density,
  streaming,
  status,
  finalAnswerStarted,
  arbejdeEfterSvar = false,
  runId,
  turStart,
  turId,
  turSlut,
  varighedSekunder,
  tokens = 0,
  workingStep,
  workingStepRunde,
  rundeEtiketter,
  tankeResumeer,
  beskedId,
  sessionId,
  config,
  onWorkExpanded,
  paceFinalAnswer = false,
  flushFinalAnswer = false,
  onAnswerPaced,
  rateRef,
}: ChatFlowPresentationProps) {
  const deferredTurn = useMemo(() => (
    config && sessionId && beskedId
      ? {
          accountId: '', conversationId: sessionId, sourceMessageId: beskedId,
          run: (request: Parameters<typeof udførDeferredTool>[1]) => udførDeferredTool(config, request),
        }
      : null
  ), [config, sessionId, beskedId])
  // Pace fra FØRSTE levende teksttegn, ikke først efter final_answer_start.
  // No-tool-svar får ingen sådan grænse fra relæet og kunne derfor arve
  // providerens store bidder, mens autonome follow-runs så fine ud. Samme
  // cursor følger nu teksten gennem syntese → slutsvar → message_stop.
  const pacingFinal = finalAnswerStarted || (paceFinalAnswer && status === 'done')
  const paced = useChatPacedBlocks(blocks, {
    live: streaming || paceFinalAnswer,
    finalAnswerStarted: pacingFinal,
    paceAllText: streaming,
    flush: flushFinalAnswer,
    rateRef,
    // Nøglen er TURENS IDENTITET, ikke runnet og ikke tidsstemplet
    // (28/10-2026, skærpet 26/11-2026). Cursoren ligger under
    // `${nøgle}:chat-text`; gav et follow-up-run en ny nøgle, faldt cursoren
    // til `''` og svaret blev pacet FORFRA — det Bjørn beskrev som «tom skærm,
    // og så starter slut besked med at pace uden for hoved».
    //
    // Før var nøglen `tur-${turStart}`. Det holdt så længe `turStart` var
    // uforanderlig, men den er TID og blev sat på ny af `follow_start`,
    // `client_turn_start`, en `origin`-frame og en run-frame med nyt id. Hver
    // af dem nulstillede pacen midt i turen. `turId` sættes én gang pr. tur
    // og bevares af alle de frames — så pacen fortsætter uanset hvad der sker
    // med hovedet, runderne eller tidsstemplet.
    //
    // Persisterede ture har ingen stream-tilstand og dermed intet `turId`;
    // der falder vi tilbage på `runId`, som er stabilt for en gemt besked.
    runId: turId ?? (turStart != null ? `tur-${turStart}` : runId),
  })
  const pacedBlocks = codeVisibleBlocks(blocks, paced)
  const targetSvar = blocks.flatMap((block) => block && block.type === 'text' ? [block.text] : []).join('')
  const vistSvar = pacedBlocks.flatMap((block) => block && block.type === 'text' ? [block.text] : []).join('')
  const svarFaerdigPacet = targetSvar.length > 0 && targetSvar === vistSvar
  const runKey = turId ?? runId ?? '__historical-message__'
  // Transportens fase; klassificering, grænse og fold afgøres alene af den delte projektion.
  const uafklaretTransport = status === 'hung' || status === 'reconnecting'
  // The visible frontier can still be traversing rounds after transport stop.
  // Those rounds remain active until their successor actually appears.
  const turenKoerer = streaming || arbejdeEfterSvar || uafklaretTransport || (paceFinalAnswer && !svarFaerdigPacet)
  const transportFase = status === 'error' ? 'failed' : status === 'interrupted' ? 'cancelled'
    : turenKoerer ? 'working' : 'settled'
  const placed = placePublishedSurfaces(blocks, pacedBlocks, transportFase === 'settled')
  const presentationSource = placed.blocks
  const presentationBlocks = placed.visible
  // Summaries may arrive after an answer but describe an earlier tool round.
  // Resolve them against the whole turn before it is split into display slots.
  const alleRundeEtiketter = { ...etiketterFraBlokke(presentationBlocks), ...rundeEtiketter }
  const synligProjektion = projectRounds({ blocks: presentationSource, visibleBlocks: presentationBlocks, phase: transportFase })
  const rundensWorkingStep = !workingStepRunde || workingStepRunde === synligProjektion.activeRoundKey
    ? workingStep : null
  const shownAnswerStarted = synligProjektion.answerStarted
  const kildeGraense = projectRounds({ blocks: presentationSource, phase: transportFase }).boundaryIndex
  const model = deriveChatFlow({ blocks: presentationBlocks, workingStep,
    rundeEtiketter, tankeResumeer, finalAnswerStarted: shownAnswerStarted,
    status: transportFase === 'working' ? 'working' : status, arbejdeEfterSvar })
  const targetModel = deriveChatFlow({ blocks: presentationSource, workingStep,
    rundeEtiketter, tankeResumeer, finalAnswerStarted, status, arbejdeEfterSvar })
  // «Runder» er værktøjskald og arbejdsrapporter — ikke tekst.
  //
  // Bjørn 14/11-2026: «hvis ingen runder er kørt i turen bør turhoved forsvinde
  // når beskeden starter, men det kræver vi tager højde for at en syntese ikk er
  // det samme som slut beskeden. og hvis der kaldes runder bør hoved forblive
  // synligt.»
  //
  // `hasObservableWork` kan ikke bruges til den sondring: den er OGSÅ sand når
  // der kun ligger synteser (`allSynthesis.length > 0`), så et rent syntese-svar
  // holdt hovedet i live gennem hele turen — også efter beskeden var begyndt.
  // Syntesen er en mellemtekst under arbejdet, ikke et værktøjskald, og den må
  // hverken tælle som runde eller forveksles med slutsvaret.
  //
  // `thinking` er udelukket af samme grund (Bjørn 14/11-2026: «hvis den første
  // blok er en tanke blok og så beskeden … ellers bliver det stående fordi du
  // tænker før du skriver i chat mode»). I chat mode tænker jeg FØR jeg skriver,
  // så næsten hver tur ville ellers bære en «runde» og holde hovedet stående
  // gennem hele beskeden — uden at et eneste værktøj var kaldt. Tænkeblokken er
  // min monolog, ikke arbejde: den kan foldes ud, men den er ikke en runde.
  const harRunder = model.workBlocks.some(
    (blok) => blok.type !== 'text' && blok.type !== 'thinking',
  )
  // The first answer boundary owns subsequent text. Never recover content by
  // comparing strings: equal prefixes may belong to distinct source blocks.
  const retainedWork = model.workBlocks
  // Et blokerende spørgsmål er ikke en arbejdsdetalje der må gemmes bag
  // turhovedets fold. Det er en samtalebesked med et svarfelt og skal stå
  // inline, synligt og tastaturtilgængeligt mens resten af arbejdet fortsat
  // kan være kompakt.
  const inlineQuestions = retainedWork.filter((block) =>
    block.type === 'tool_use' && block.name === 'pause_and_ask')
  const pauseApprovals = blocks.filter((block) => block?.type === 'routine_pause_approval')
  const billedArbejde = streaming
    ? levendeBilledArbejde(afslutForladteKald(blocks, true).flatMap(b => b?.type === 'tool_use' ? [b] : []))
    : null
  // These blocks are created only by the verified stream/history contract.
  const registeredCards = model.segmenter.filter(segment => segment.plassering === 'foer')
    .flatMap(segment => segment.blokke).filter((block) =>
      block.type === 'tool_use' && block.registeredPresentation === true)
  // Late rounds keep their original slots between answer segments.
  const HALEBLOKKE_UDEN_RUNDE = new Set<ContentBlock['type']>(['progress', 'approval'])
  const efterSegmenter = model.segmenter.filter((segment) =>
    segment.slags === 'runde'
    && segment.plassering === 'efter'
    && segment.blokke.some((block) => !HALEBLOKKE_UDEN_RUNDE.has(block.type)
      && !(block.type === 'tool_use' && block.registeredPresentation)))
  // Blokkene ejes nu af hale-containeren. Folden må ikke også vise dem —
  // dobbelt ejerskab er præcis det KONTRAKT 1b værner mod. Referencerne er
  // identiske (`segmenter` og `workBlocks` bygges fra samme liste), så et
  // sæt på objektidentitet rammer præcist.
  const efterBlokke = new Set<ContentBlock>(
    efterSegmenter.flatMap((segment) => segment.blokke))
  // RUNDERNES PLACERING (27/11-2026, side-bfbddc76a8). Transkriptet ejer
  // rækkefølgen: i den ordnede flade ligger en sen runde ALTID i sin egen
  // container mellem synteserne, og den bliver der — også efter turen. Før
  // blev den kopieret ind i foldens arbejdslog ved turens slutning, hvor
  // linjegrupperingen smeltede den sammen med de tidlige runder: ved
  // udfoldning dukkede R1/R2 op som ÉN linje øverst, ikke mellem synteserne.
  //
  // MÅLT 27/11-2026: rettelsen ramte kun den ordnede gren. Filteret havde en
  // ekstra gren — `!streaming && !arbejdeEfterSvar && svarFaerdigPacet &&
  // !explicitProtocol` — som efter turen lukkede ALT igennem naar fladen ikke
  // bar `code_answer_protocol`. Derfor stod R1/R2 stadig smeltet sammen i
  // folden i den uordnede gren, mens de samtidig laa i svar-lanen: samme fejl
  // som side-bfbddc76a8, blot i den anden halvdel af fladen. Vagten i
  // `rundeLivscyklus.test.tsx` brugte `code_answer_protocol: 1` og kunne
  // derfor ikke se den.
  //
  // `efterBlokke` er nu ubetinget: en blok der ejes af en hale-container maa
  // aldrig ogsaa ligge i folden. Er der ingen placerings-data (ældre
  // persisterede ture) er saettet tomt, og alt arbejde bliver i folden som før.
  const harVaerktoejsrunde = presentationSource.some(block => block?.type === 'tool_use')
  const harTekst = presentationSource.some(block => block?.type === 'text')
  const foldWork = retainedWork.filter((block) =>
    block.type !== 'routine_pause_approval'
    && (block.type !== 'tool_use' || (block.name !== 'pause_and_ask' && !block.registeredPresentation))
    && !efterBlokke.has(block)).map(block =>
      // An ordinary text turn may contain private thinking without a tool
      // round. Keep its active line stable, without exposing that monologue.
      block.type === 'thinking' && !harVaerktoejsrunde && harTekst ? { ...block, thinking: '' } : block)
  // Generated attachments retain their original segment and delivery phase.
  const turDoed = status === 'interrupted' || status === 'error'
  // `hung` and `reconnecting` are unresolved transport states, not proof that
  // terminal delivery was committed. Keep generated presentations behind the
  // same runtime-owned phase gate until `final_answer_start` arrives. A
  // completed persisted legacy turn remains visible through the status fallback.
  const turAfventerLeverance = status === 'working' || status === 'hung' || status === 'reconnecting'
  const faseErSlutsvar = finalAnswerStarted || (!turAfventerLeverance && !turDoed)
  const venterPaaLeverance = (!faseErSlutsvar && !turDoed)
    || (paceFinalAnswer && !svarFaerdigPacet && !turDoed)
  const erLeverance = (block: ContentBlock): boolean =>
    (block.type === 'file' || block.type === 'image' || block.type === 'video')
    && block.delivery !== 'published'
    && String(block.kilde || '') === 'generated'
    && !!String(block.attachment_id || '').trim()
  // Leverancen holdes tilbage MENS pacen ruller — og slipper derefter ind i
  // svar-lanen på sin EGEN plads.
  //
  // Målt 29/10-2026 (Bjørn: «widget bliver vist 2 gange nu? men i bunden af
  // beskeden?»): dengang blev leverancen filtreret ud af svar-lanen og
  // genopstillet i en bundblok, så den stod to steder. Bundblokken er væk nu
  // (se `tegnBlokke`), så der er ÉN ejer: den gruppe af leverance-blokke der
  // står hvor rækkemodellen lagde den.
  const tegnBlokke = (raw: ContentBlock[], hale = false) => {
    const blokke: ContentBlock[] = []
    for (const rawBlock of raw) {
      const cleanText = rawBlock.type === 'text' ? udenPladsMarkoer(rawBlock.text) : null
      const b = rawBlock.type === 'text'
        ? { ...rawBlock, text: cleanText!, ...(cleanText !== rawBlock.text ? { ackTurn: undefined, streamIndex: undefined } : {}) }
        : rawBlock
      const previous = blokke.at(-1)
      // Transport fragments of one document stay one Markdown paragraph.
      // Explicit block identities and delivery boundaries remain separate.
      if (b.type === 'text' && previous?.type === 'text' && !b.blokId
        && !previous.blokId && b.delivery === previous.delivery
        && !(previous.text.includes('```jarvis-ui') && b.text.includes('```jarvis-ui'))) {
        blokke[blokke.length - 1] = { ...previous, text: previous.text + b.text, ackTurn: undefined, streamIndex: undefined }
      } else blokke.push(b)
    }
    const grupper: Array<{ slags: 'tekst' | 'leverance'; blokke: ContentBlock[] }> = []
    for (const block of blokke) {
      const slags = erLeverance(block) ? 'leverance' : 'tekst'
      const sidste = grupper[grupper.length - 1]
      if (sidste && sidste.slags === slags) sidste.blokke.push(block)
      else grupper.push({ slags, blokke: [block] })
    }
    return grupper.map((gruppe, i) => (gruppe.slags === 'leverance'
      ? (venterPaaLeverance ? null : (
        <div key={`leverance-${i}`} className="chat-flow-leverance" data-leverance="widget"
          data-ankomst={faseErSlutsvar ? 'ankommet' : 'afbrudt'}>
          <BlocksRenderer blocks={gruppe.blokke} density={density} streaming={streaming} bevarBlokke
            beskedId={beskedId} config={config} />
        </div>
      ))
      : (
        <BlocksRenderer key={`tekst-${i}`} blocks={gruppe.blokke} density={density} bevarBlokke
          streaming={streaming} hale={hale} beskedId={beskedId} config={config} />
      )))
  }
  const onAnswerPacedRef = useRef(onAnswerPaced)
  onAnswerPacedRef.current = onAnswerPaced
  // ── Overdragelsen er AFKOBLET foldens varighed (Bjørn 9/12-2026) ──────
  //
  // Her stod `setTimeout(…, CODE_FOLD_MS + 50)`: overdragelsen fra den levende
  // række til den persisterede ventede på at fold-animationen var færdig. Det
  // er to ure for den samme begivenhed, og det ene (animationens) må ikke
  // styre det andet (pacingens).
  //
  // Signalet er `svarFaerdigPacet` — pacerens EGEN cursor har indhentet
  // kilden. Det er et semantisk faktum, ikke et ur: der er ikke mere tekst at
  // rulle ud. Trin 0 målte at et instant skift giver 0 px scrollhop, så der
  // er intet layout-hop at skjule bag en forsinkelse.
  //
  // Konsekvensen er den Bjørn bad om: overdragelsen sker i samme frame som
  // pacen er færdig, uanset om fold-varigheden er 379 ms, 200 ms eller 0.
  useEffect(() => {
    if (!paceFinalAnswer || !svarFaerdigPacet || streaming || arbejdeEfterSvar || uafklaretTransport) return
    onAnswerPacedRef.current?.()
  }, [paceFinalAnswer, svarFaerdigPacet, streaming, arbejdeEfterSvar, uafklaretTransport, efterSegmenter.length])
  // «Aktiv» er arbejdsfasen: Jarvis kører og har ikke begyndt at svare endnu.
  // Uden for den er turen enten afsluttet eller svaret er begyndt — og så
  // klapper hovedet sammen og arbejdet lægger sig som detaljer.
  // «Aktiv» betyder «turen kører og rundelinjen er dens ansigt». Den må ikke
  // kræve `!finalAnswerStarted`: med «gem turhoved til det foldes» (14/11-2026)
  // findes hovedet ikke før turen er slut, så rundelinjen skal blive stående
  // gennem slutsvaret. Målt: uden denne gren faldt `arbejdeAabent` tilbage på
  // `aaben` = true, og arbejdsdetaljerne overtog pladsen mens turen kørte.
  const aktiv = streaming || arbejdeEfterSvar || uafklaretTransport
  // KUN rundelinjen fader — synteselinjen bliver stående. Første udgave satte
  // attributten på den fælles wrapper `chat-flow-activity`, så både syntese og
  // runde forsvandt i samme fade og skærmen blev tom (Bjørn 22/10-2026: «det
  // var kun runde linjen.. ikk syntese linjen»). Rundelinjen bliver i DOM'en
  // mens pacen ruller, så Jarvis-markørens animation og layoutet ikke hopper,
  // og fader ind igen når pacen er forbi. Korte synteser når ikke tærsklen
  // (420 ms) og blinker derfor aldrig.
  // ── Samme livscyklus som code mode (målt 28/11-2026) ───────────────────
  //
  // Her stod `aktiv && targetSvar.length > 0 && !svarFaerdigPacet` — altså
  // pacerens cursor. Det er samme fejl som code mode havde: «paceren har
  // indhentet det modtagne» er ikke «syntesen er færdig». Chat mode deler
  // `usePacingWorkLine`, så den arver den nye kontrakt: linjen viger mens en
  // syntese skrives, og vender tilbage når den er færdigpræsenteret.
  //
  // Signalet er den VISTE tekst, ikke kilden (Bjørn 9/12-2026).
  //
  // Her læste gaten `blocks` — de rå blokke. Den var derfor sand i samme frame
  // som serveren leverede syntesen, længe før et eneste tegn var malet.
  // Bjørns kontrakt er den modsatte: «den aktive rundelinje afleveres ved
  // første faktisk synlige syntesetegn — ikke ved modtagelse af svaret».
  //
  // `vistSvar` er pacerens cursor projiceret gennem `codeVisibleBlocks`, altså
  // det der faktisk står på skærmen. Er den tom, er der intet synligt tegn, og
  // linjen bliver stående uanset hvor meget kilden er foran.
  const sidsteBlokChat = pacedBlocks[pacedBlocks.length - 1]
  const sidsteErTekstChat = sidsteBlokChat?.type === 'text' && sidsteBlokChat.text.trim().length > 0
  const synteseSkrivesChat = (aktiv || paceFinalAnswer) && sidsteErTekstChat
  const skjulAktivRunde = usePacingWorkLine(synteseSkrivesChat)
  const activeLine = model.visibleSynthesis.at(-1)
  // Den levende syntese er den seneste tekstblok i arbejdet — men kun hvis
  // den HAR indhold. En ny tekstblok starter tom, og det tidligere
  // `…?.text.trim() || null` rev linjen ned i netop det øjeblik: den gamle
  // forsvandt, der blev et glip, og den næste kom streamende bagefter
  // (Bjørn 17/10-2026). Vi springer tomme blokke over, så den forrige tekst
  // står stille indtil den nye har noget at vise.
  //
  // `noegle` er blokkens indeks i arbejdet. Det skifter KUN når syntesen
  // erstattes — ikke mens teksten vokser — så visningen kan opdatere på
  // stedet i stedet for at krydsfade ved hvert tegn.
  const levendeSyntese = (() => {
    for (let i = model.workBlocks.length - 1; i >= 0; i--) {
      const blok = model.workBlocks[i]
      if (blok && blok.type === 'text' && blok.text.trim()) {
        const tekst = blok.text.trim()
        // Removing trailing whitespace leaves every retained UTF-16 offset
        // unchanged; removing a prefix would invalidate the server offsets.
        const sammePraefiks = tekst === blok.text.trimEnd()
        return { tekst, noegle: i, ackTurn: sammePraefiks ? blok.ackTurn : undefined,
          streamIndex: sammePraefiks ? blok.streamIndex : undefined }
      }
    }
    // Femte gate, målt 22/10-2026: `model.workBlocks` er PACET. Når slutsvaret
    // begynder, er de pacede arbejdsblokke tømt — så synteselinjen forsvandt
    // mens rundelinjen blev. Syntesen skal blive stående gennem
    // pacing-vinduet, så vi falder tilbage til de RÅ blokke. Kun teksten
    // bruges til visning; paceren rører ikke denne vej.
    //
    // KUN når slutsvaret er begyndt (side-f9ab36ac9d, fejl 2). Før da er de
    // pacede arbejdsblokke ikke «tømt» — cursoren står bare på nul, fordi
    // paceren endnu ikke har sat første tegn. Faldt vi dér tilbage til de rå
    // blokke, blev HELE den modtagne tekst tegnet i folden i første frame
    // (målt: 290 tegn) og faldt så til 2 i næste: et dump i folden efterfulgt
    // af en nulstilling. Rå tekst må aldrig komme uden om paceren.
    if (kildeGraense >= 0 || !finalAnswerStarted) return null
    for (let i = targetModel.workBlocks.length - 1; i >= 0; i--) {
      const blok = targetModel.workBlocks[i]
      if (blok && blok.type === 'text' && blok.text.trim()) {
        return { tekst: blok.text.trim(), noegle: i }
      }
    }
    return null
  })()
  const activeSynthesis = levendeSyntese?.tekst ?? null
  // Hovedet skal stå fra FØRSTE ord — også i det vindue hvor turen lige er
  // startet og der endnu ikke er rapporteret arbejde eller synteser.
  // (Bjørn 17/10-2026: «lige som i code mode skal turhoved vises hele tiden
  // før de første ord».) Uden `streaming` her manglede hovedet netop i det
  // øjeblik turen begyndte, og dukkede først op bagefter.
  // Uret tælles op fra `turStart` og måles til `turSlut` (sat ved
  // `message_stop`) — ikke til `aktiv`, som bliver falsk allerede når svaret
  // begynder. Det giver det rigtige tal gennem hele turen.
  //
  // VENDT 14/11-2026 (Bjørn): «sekunder Xs i turhoved skal forsvinde når
  // turen er slut. og vises mens turen køre». Den tidligere regel var det
  // modsatte — uret blev frosset og STOD i hovedet bagefter (17/10-2026:
  // «ueret skal osse når strømmen er forbi»), og persisterede ture viste
  // deres udledte varighed for evigt. Et tal der står stille på en færdig
  // tur beskriver noget der allerede er sket; det hører i en log, ikke i et
  // hoved der skal fortælle hvad der sker NU.
  //
  // Beregningen bliver stående uanset `streaming`: den bærer stadig
  // `varighedSekunder` for persisterede ture, og `visTurhoved` nedenfor læser
  // den. Det er kun VISNINGEN der gates.
  const sekunder = useTurSekunder(turStart, turSlut) ?? varighedSekunder ?? null
  // Hovedet er turens skillestreg — ikke en overskrift for værktøjskald.
  // (Bjørn 17/10-2026: «tur hoved vises ikke hvis han ikk kalder tools… det
  // skal være der osse uden tool kald».) Derfor bæres det af tre ting: der er
  // arbejde at folde, turen kører, eller vi kender dens varighed.
  const harArbejde = model.hasObservableWork
  // A turn can stop during its opening, before any tool or answer exists.
  // Its observed content must still have a disclosure after streaming stops.
  const harUafsluttetArbejde = model.finalBlocks.length === 0 && model.workBlocks.length > 0
  // Keep the header through transport completion and the remaining paced text.

  // HOVEDET ER FIRE TILSTANDE, IKKE EN KOMPONENT MED EN FØDSEL OG EN DØD
  // (Bjørn 18/11-2026: «hvornår og hvorfor folder deres hoved? … det sker ofte
  // hovedets fold bliver til et blink»).
  //
  // MÅLT 18/11-2026 i ChatGPT-mobilens udpakkede `oai_reasoning`-modul
  // (`~/rea/reasoning/`, `ReasoningView.js`): deres hoved er ÉN komponent med
  // fire række-typer — `Summary`, `History`, `Active`, `Placeholder` — og
  // overgangen mellem dem er et `kind`-skift på en række der ALLEREDE står
  // der. Der findes ingen frame hvor turens ansigt er væk, fordi der ikke er
  // noget der monteres eller afmonteres. `Summary` er den foldede form af
  // præcis det samme indhold som `History` viser udfoldet.
  //
  // Vores regel var det modsatte: `!turenKoerer` betød at hovedet blev
  // AFMONTERET når turen sluttede, og gruppen åbnede igen ved hver ekstra
  // runde (`arbejdeEfterSvar`). Hver runde var en hel fold-cyklus — derfor
  // blinker det proportionalt med antallet af runder, ikke med tiden.
  //
  // Reglen er derfor vendt: hovedet STÅR gennem hele turen og skifter ord i
  // stedet for at skifte eksistens. Ordene findes allerede i `hovedTekst`
  // (`chatFlowModel.ts:101`) — «Tænker»/«Arbejder» mens den kører,
  // «Tænkte»/«Arbejdet» når den er færdig, «Afbrudt» og «Fejlede» som de to
  // terminale. Fire tilstande, ét element.
  //
  // Persisteret historik uden runder får stadig intet hoved: dér ville der
  // stå et resultat på en tur der ikke har noget at folde ud, og `harRunder`
  // er den ærlige grænse mellem «denne tur har et forløb» og «den har ikke».
  const visTurhoved = (turenKoerer && !synligProjektion.onlyThinking)
    || harRunder
    || harUafsluttetArbejde
    || model.hovedTilstand === 'afbrudt'
    || model.hovedTilstand === 'fejlet'
  // Mens turen kører, er rundelinjen turens ansigt. Den ejer sin EGEN gate:
  // lå den inde i hovedets fragment, forsvandt den sammen med det hoved den
  // skulle overlevere til (målt 14/11-2026: `.rv-tur` var barn af samme gren,
  // og hele fragmentet var betinget af `visTurhoved`).
  const visArbejdsgruppe = turenKoerer || harRunder || harUafsluttetArbejde || synligProjektion.onlyThinking
  // Rundelinjen må aldrig vise et internt tool-navn. Modellen filtrerer de
  // rå working_step-værdier; indtil den menneskelige etiket er klar, står en
  // rolig fallback i samme stabile celle UNDER syntesen — ikke i turhovedet.
  //
  // Turhovedet ejer allerede den overordnede tilstand «Arbejder». Backendens
  // generiske working_step med samme ord er derfor ikke en ny oplysning i
  // rundelinjen. Mellem de konkrete forklaringer («Læser filen», «Tester …»)
  // viser den i stedet den aktuelle indre fase: «Tænker».
  const generiskArbejde = /^arbejder(?:\s*(?:…|\.\.\.))?$/i.test(activeLine?.trim() ?? '')
  // Placeholder-tilstanden (turen er startet, intet arbejde, intet svar endnu)
  // bærer INGEN rundetekst: turhovedet siger allerede «Tænker», og to ens ord
  // lige under hinanden er ikke en oplysning men støj. Tilstanden viser i
  // stedet kun tilstedeværelses-ringen — se gaten nedenfor.
  // OVERLEVERINGEN: mens hovedet venter, ER rundelinjen turens ansigt — så
  // den skal sige hvad hovedet ville have sagt. Uden denne gren stod der
  // kun en puls uden ord i det vindue hvor turen lige var startet, og den
  // tekst brugeren mistede var præcis den hovedet bærer (`model.hovedTekst`:
  // «Tænker» / «Arbejder»). Målt 14/11-2026: `getByText('Tænker')` fandtes
  // ikke længere i calm mode efter splittet.
  const rundeTekst = harArbejde
    ? (!activeLine || generiskArbejde ? 'Tænker' : activeLine)
    : turenKoerer
      ? model.hovedTekst
      : null

  // ÉN gate — samme form som code mode (`RaekkeTranskript.tsx:434/449/469`).
  //
  // Bjørn 22/10-2026, fjerde runde: «ja gør som i code mode.. det virker». Jeg
  // havde bygget fem gates (`visArbejdslinje`, `aaben`, `rammeAaben`,
  // `arbejdeAabent`, `levendeSyntese`) for at holde linjerne synlige gennem
  // pacing-vinduet — og hver rettelse flyttede fejlen til den næste, fordi
  // `rammeAaben` holdt rammen åben efter at hovedet havde foldet. Resultatet
  // var at foldet så ud som om det ventede på pacen.
  //
  // Code mode har ikke det problem, fordi der kun er ÉN gate: `aaben` følger
  // svarets start, og gruppen skjules i samme frame som hovedet folder. Chat
  // mode gør nu præcis det samme. Glidningen bliver stående i CSS'en, så
  // foldet glider frem for at blinke — men det sker ved svarets start, ikke
  // når pacen er færdig.
  // Folden huskes på beskedens identitet, ikke på komponentinstansen. Målt
  // 30/10-2026 (`foldRemount.maaling.test.tsx`): et remount nulstillede den —
  // og overgangen live → persisteret ER et remount, fordi den levende række
  // afmonteres når turen slutter. `runId` er den fælles nøgle: den levende
  // række har `activeRunId`, og den persisterede besked bærer samme id i
  // `run_id`. Uden nøgle opfører den sig som før (rent lokal state).
  const [aabenManuelt, setAabenManuelt] = useFoldHukommelse(runId ?? beskedId, turId)
  // The head is introduced only after the first actual fold. A persisted
  // manual choice also proves that the fold has already happened, even if a
  // reconnect temporarily puts the visible frontier behind the answer.
  const harFoldet = shownAnswerStarted || aabenManuelt !== null
  // The first visible answer closes this turn once. Reconnect or a temporary
  // cursor rollback must not reopen it; a subsequent manual choice still wins.
  useEffect(() => {
    if (shownAnswerStarted && !synligProjektion.onlyThinking && aabenManuelt === null) setAabenManuelt(false)
  }, [shownAnswerStarted, synligProjektion.onlyThinking, aabenManuelt, setAabenManuelt])
  // Låsen beskyttede SVARET, og 14/11-2026 blev folden bundet til TUREN fordi
  // hovedet dengang ikke fandtes under streamen: lukkede gruppen ved slutsvaret,
  // forsvandt både rundelinje og ur (målt: `data-aaben=false`).
  //
  // Den begrundelse er væk 18/11-2026, hvor hovedet findes hele turen — og
  // Bjørn 27/11-2026 kræver det modsatte: «foldet skete stadig ikk før slut
  // beskeden». Folden hører til svarets BEGYNDELSE, ikke turens afslutning.
  // Rundelinjen forsvinder ikke med den: den vises netop når folden er lukket
  // (se `!arbejdeAabent`-grenen nedenfor).
  const arbejdeKoerer = streaming || arbejdeEfterSvar || uafklaretTransport
  // One disclosure controls early work and the original slots of late rounds.
  // Foldbeslutningen ejes af den delte projektion (Unified Round, trin 3) — ingen lokal gate.
  const projektion = projectRounds({
    blocks: presentationSource, visibleBlocks: presentationBlocks,
    phase: transportFase, manualOpen: aabenManuelt,
  })
  const aaben = projektion.headOpen
  const turHovedRef = useRef<HTMLButtonElement>(null)
  const huskTurHovedPosition = useFoldPosition(turHovedRef, aaben)
  // Den levende linje er projektionens AKTIVE runde (eller venteren før første runde) —
  // ikke en lokal fold-gate. Den står frem uanset om hovedet er åbent.
  // En virkelig runde tegnes af Arbejdsforloeb på sin plads. Den generiske
  // ventelinje bruges kun inden der findes arbejde at tegne.
  const liveLinje = turenKoerer && projektion.activeRoundKey === null
    && !projektion.answerStarted && !foldWork.some(block => block.type !== 'text' || block.text.trim())
  // Arbejdsdetaljerne under rundelinjen. Mens der arbejdes er de foldet
  // sammen som udgangspunkt — den levende linje er nok — men Bjørn kan folde
  // dem ud UNDER streaming (17/10-2026: «runde linjen under streaming bør
  // have > i ende og kunne foldes ud»). Efter turen følger de turhovedets
  // fold, som før.
  // ── Folden er ren CSS-animation (Bjørn 28/11-2026) ─────────────────────
  //
  // Her stod en `foldNede`-state der blev sat af `transitionend` på gruppen,
  // og `skjulSvar = !foldNede` blev brugt som `data-fold-pending` →
  // `visibility: hidden` på svaret. Hensigten var at holde svaret usynligt
  // indtil fold-animationen var færdig. Men det gjorde paceren til en skjult
  // skribent: den skrev bag en usynlig overflade, og når folden løftede
  // sløret, stod der allerede pacet tekst — det «dump» Bjørn afviser.
  //
  // Nu bærer folden kun sin egen `data-aaben`, og svaret ligger under gruppen
  // i layoutet og glider op i samme bevægelse som folden kollapser. Pacing og
  // fold er uafhængige, præcis som de skal være. Ingen state, intet ur.
  // Once revealed, retain the details through the outer fold's transition.
  const detailsRunRef = useRef<string | null>(null)
  if (aaben) detailsRunRef.current = runKey
  const detailsMounted = aaben || !turenKoerer || detailsRunRef.current === runKey

  const lastPresentedSegment = [...model.segmenter].reverse().find(segment =>
    segment.blokke.some(b => b.type !== 'text' || b.text.trim().length > 0))
  // ── DET FLADE DOKUMENTFLOW (26/11-2026) ────────────────────────────────
  //
  // Bjørn: «det vigtigste er at gøre foldet irrelevant for pacens funktion»,
  // og GPT's tredje krav: «en runde uden for hovedet er stadig arbejde, men
  // dens container skal forblive synlig indtil turafslutningen».
  //
  // Den gamle struktur er TRE containere i fast rækkefølge: hoved, arbejde,
  // svar. Den kan ikke udtrykke Besvarelse A → Runde 1 → Besvarelse B, fordi
  // A og B ligger i samme container og runden i en anden. Rækkefølgen findes
  // nu som data i `model.segmenter`, og her bliver den til DOM i den orden.
  //
  // Hver container har sin egen React-key fra segmentets `nøgle` (se
  // `saetNoegler` i chatFlowModel) — ikke fra dets position. En reconnect der
  // udfylder et hul, eller en `skillFlade` der præpendes, forskubber
  // positionen men ikke kilden, så containeren beholder sin instans.
  //
  // `plassering` bærer LEVETIDEN, ikke rollen: et runde-segment efter
  // slutsvaret er stadig arbejde, men det bliver stående til turen slutter.
  // Den flade gren tager KUN over når rækkefølgen faktisk afviger fra den
  // gamle struktur — altså når et runde-segment med RIGTIGT arbejde ligger
  // efter en besvarelse.
  //
  // `progress` og `approval` tæller ikke: begge er blokke der hører til et
  // KALD, men som ved persistens kan havne efter slutsvaret. `progress` bliver
  // samlet sidst i `content_json` (se `ANSWER_BOUNDARY_TYPES`), og en
  // `approval` der ikke kunne matches til sit kald bliver lagt sidst af
  // `indsaetVedKald`. Ingen af dem er en ny runde — og uden denne udelukkelse
  // ville hver persisteret tur med et værktøjskald eller en godkendelse tage
  // den flade gren og rive de målte gates ned.
  // `fladtFlow` er AFLYST (Bjørn 27/11-2026). Den valgte mellem to
  // indre strukturer under `.chat-flow-answer`, og det var selve koblingen:
  // besvarelsen blev remountet i det øjeblik en hale-runde gjorde grenen sand.
  // Sondringen lever nu som `plassering` i modellen og som `efterSegmenter`
  // ovenfor — strukturen skifter ikke, kun hvilken container der ejer hvad.

  return (
    // `control` er kun en chat-flade (14/11-2026). `BlocksRenderer` deles med
    // `RaekkeTranskript` (code mode), så uden denne Provider ville slideren
    // også dukke op i maskinrummet. Kontekstens default er falsk — glemmer
    // nogen at sætte flaget, forsvinder fladen frem for at dukke op forkert.
    <FladeKontrolContext.Provider value>
    <FladeApiContext.Provider value={config}>
    {/* Fladens præsentationsidentitet (8/12-2026). Uden den gemmer fladen
        intet — den kan ikke skelnes fra en anden flade med samme struktur.
        `instans` sættes af `NativeRichBlock` ud fra blokkens egen identitet,
        så to identiske flader i samme besked ikke deler historik. */}
    <FladePraesentationContext.Provider
      value={{ sessionId: sessionId ?? '', beskedId: beskedId ?? '', instans: '' }}
    >
    <FladeDeferredTurnContext.Provider value={deferredTurn}>
    <div className="chat-flow">
      {visTurhoved ? (
          <TurHoved
            knapRef={turHovedRef}
            skjult={!harFoldet}
            aaben={aaben}
            foldbar={harArbejde || harUafsluttetArbejde}
            koerer={arbejdeKoerer}
            /* Uret er ikke bundet til `streaming` (14/11-2026): hovedet er
               turens RESULTAT og findes først når turen er slut — netop dér
               hvor `streaming` er falsk. Bandt vi tallet til streamen, ville
               hovedet stå uden ur præcis i den fase det nu ejer. */
            sekunder={sekunder}
            tekst={model.hovedTekst}
            /* Token-tallet er ikke bundet til `streaming` (14/11-2026), af
               samme grund som uret: hovedet findes netop i den fase hvor
               streamen er slut. Bandt vi tallet til streamen, stod hovedet
               uden sit resultat præcis når det skulle vise det. */
            meta={tokens > 0
              ? <span className="rv-turMeta">~<RullendeTokens tokens={tokens} /> output</span>
              : null}
            levende={streaming}
            onToggle={() => {
              huskTurHovedPosition()
              const naeste = !aaben
              setAabenManuelt(naeste)
              if (naeste) onWorkExpanded?.()
            }}
          />
      ) : null}
      {/* Chat mode viser én levende statuslinje ad gangen. Den erstattes
          på stedet under turhovedets streg og forsvinder, når svaret
          begynder. De fulde arbejdsdetaljer er fortsat tilgængelige ved
          at folde en afsluttet tur ud.

          Bjørn 20/10-2026: «synteser og runder forsvinder i et blink».
          `hidden` er `display: none` i ÉN frame — der er ingen højde at
          animere fra, så hele billedet rykker sammen med præcis linjernes
          højde. Gruppen bliver derfor stående i DOM'en, og den ydre ramme
          glider fra `1fr` til `0fr` (grid-rækker kan animeres i både
          Chromium og Safari; `height: auto` ville kræve `interpolate-size`,
          som kun Chromium har). */}
      {visArbejdsgruppe ? (
          <div className="chat-flow-gruppe-ydre" data-aaben={aaben ? 'true' : 'false'}
            /* `inert` er den ærlige erklæring om den lukkede fold (18/11-2026):
               indholdet bliver i DOM'en så rækken kan animere, men det er
               fjernet fra tilgængelighedstræet og tab-rækkefølgen. Uden den
               ville skjult arbejde være læsbart for skærmlæsere og søgbart i
               DOM'en — prisen for at fjerne blinket må ikke være usynligt
               indhold der alligevel kan tilgås. */
            {...(aaben ? {} : { inert: true })}>
            <div className="chat-flow-gruppe" aria-hidden={!aaben}>
            {/* INDHOLDET BLIVER I DOM'EN (18/11-2026 — blink 1).
                Før var denne blok betinget af `aaben`, så den blev AFMONTERET
                i samme frame som rammen begyndte at glide fra `1fr` til
                `0fr`. Der var da intet indhold tilbage at animere, og folden
                blev et hop i stedet for en glidning — præcis det CSS'en blev
                bygget til at undgå 20/10-2026.
                Nu styrer `visArbejdsgruppe` om indholdet FINDES, og `aaben`
                styrer kun om det er SYNLIGT (via rammens rækkehøjde og
                `aria-hidden`). Så glider det ud i stedet for at forsvinde. */}
            {(!aaben || liveLinje) && (harArbejde || turenKoerer || levendeSyntese || model.arbejdsTilstand === 'placeholder') ? (
              <div className="chat-flow-activity chat-flow-activity--living chat-flow-activity--motion-safe"
                data-testid="chat-flow-activity" role="status" aria-live="polite" aria-atomic="true"
                aria-label={[activeSynthesis, rundeTekst].filter(Boolean).join('. ')}>
                {/* MÅLT 14/11-2026: hele denne blok var betinget af
                    `!arbejdeAabent`, så fold-pilen forsvandt i samme frame som
                    man foldede ud — der var ingen vej tilbage. Syntesen og
                    rundelinjen skal stadig vige for den udfoldede kronologi,
                    men FOLD-KNAPPEN må ikke forsvinde med dem. */}
                {/* Den levende syntese hører til en tur der kører. Efter turen blev den
                    monteret i samme frame som folden lukkede og bragte hele syntesens
                    højde (målt 15/12-2026: 727→1423 px i én frame) ind i rammen der
                    netop skulle glide til 0fr. */}
                {(!aaben || liveLinje) && levendeSyntese && turenKoerer ? (
                  <div className="chat-flow-live-synthesis" data-testid="chat-flow-live-synthesis"
                    aria-hidden="true">
                    <SynteseLinje tekst={levendeSyntese.tekst} noegle={levendeSyntese.noegle}
                      ackTurn={'ackTurn' in levendeSyntese ? levendeSyntese.ackTurn : undefined}
                      streamIndex={'streamIndex' in levendeSyntese ? levendeSyntese.streamIndex : undefined} />
                  </div>
                ) : null}
                {(!aaben || liveLinje) && (rundeTekst || turenKoerer || model.arbejdsTilstand === 'placeholder') ? (
                  <div className="chat-flow-round" data-testid="chat-flow-round"
                    data-pacing-skjult={skjulAktivRunde ? '' : undefined}>
                    <div className="chat-flow-round-line" data-testid="chat-flow-round-line"
                      aria-hidden="true">
                      <span className="chat-flow-presence" data-testid="chat-flow-presence">
                        <JarvisRing size={15} spinning tone="working" />
                      </span>
                      {rundeTekst ? (
                        <span className="chat-flow-round-label" data-testid="chat-flow-round-label">
                          <TitelCrossfade tekst={rundeTekst} aktiv className="linje-titel shimmer" />
                        </span>
                      ) : null}
                      {/* Uret og token-tallet bor i HOVEDET, ikke her.
                          Bjørn 14/11-2026: «du har blandet turhoved ind i
                          rundelinjen i stedet for at lade dem være adskilt».
                          De blev flyttet herned for at dække et vindue hvor
                          hovedet ikke findes — men det gjorde rundelinjen
                          til en kopi af hovedet. De to linjer har hver sin
                          opgave: rundelinjen siger HVAD der sker nu, hovedet
                          siger HVAD turen kostede. Tallet hører i resultatet. */}
                    </div>
                  </div>
                ) : null}
                {/* Ingen fold-pil her (Bjørn 14/11-2026: «den skal væk»).
                    Den stod som en selvstændig `>` UNDER rundelinjen, fordi
                    aktivitetsgruppen er `display: block` — så den faldt på sin
                    egen linje og læste som en tredje, løsrevet ting i stedet
                    for som en del af runden.

                    Opdelingen er også den rigtige: rundelinjen er STATUS og
                    bærer ingen affordances; hovedet er RESULTATET og har
                    fold-pilen. Under turen er der intet at folde ud — den
                    levende linje ER visningen. Efter turen folder man via
                    `button.rv-tur`. */}
              </div>
            ) : null}

            {/* Arbejdsdetaljerne bliver OGSÅ i DOM'en (18/11-2026 — blink 1,
                anden halvdel). De var de sidste der blev afmonteret ved lukket
                fold: man foldede ud, klikkede luk, og i samme frame som rækken
                begyndte at glide var indholdet væk — rækken gled tom.
                Gaten er derfor ikke `arbejdeAabent` alene, men tre tilfælde:
                  · brugeren har åbnet folden        → monteret og synligt
                  · turen er slut                    → monteret, rammen skjuler
                  · turen kører og er ikke åbnet     → IKKE monteret
                Det sidste er ikke en undtagelse for nemhedens skyld: i den
                levende fold har detaljerne aldrig været vist (rundelinjen er
                turens ansigt), så der er intet at animere — og `foldWork` er
                fyldt allerede under streaming, så en ubetinget montering ville
                vælte hele arbejdsloggen ind under rundelinjen midt i turen.
                Prisen i de to første tilfælde holdes nede af rammen: den
                lukkede gruppe er `display: none`, så browseren springer layout
                og maling af undertræet over. */}
            {foldWork.length > 0 && detailsMounted ? (
              <div className="chat-flow-work-details raekkevisning">
                <Arbejdsforloeb blocks={foldWork} streaming={turenKoerer}
                  rundeEtiketter={alleRundeEtiketter} beskedId={beskedId} config={config}
                  aktivLinje={aaben && projektion.activeRoundKey !== null} aktivRundeKey={projektion.activeRoundKey} workingStep={rundensWorkingStep} turSekunder={sekunder} />
              </div>
            ) : null}
            </div>
          </div>
      ) : null}

      {billedArbejde ? <BilledArbejdeAnimation arbejde={billedArbejde} config={config} /> : null}
      {inlineQuestions.length > 0 ? (
        <div className="chat-flow-inline-question">
          <BlocksRenderer blocks={inlineQuestions} density={density} streaming={streaming}
            beskedId={beskedId} config={config} />
        </div>
      ) : null}

      <RegisteredPresentations blocks={registeredCards} />
      {pauseApprovals.length > 0 ? <BlocksRenderer blocks={pauseApprovals} density={density} streaming={false} config={config} /> : null}

      {/* The same ordered segment tree is used live and in history. */}
      {model.segmenter.some(s => s.slags === 'besvarelse' || s.plassering === 'efter') ? (
        <div className="chat-flow-answer chat-flow-answer--ordered">
          {model.segmenter.filter((segment) => segment.slags === 'besvarelse' || segment.plassering === 'efter')
            .map((segment, _pos, alle) => segment.slags === 'besvarelse' ? (
              // Besvarelsen nøgles på sin plads blandt besvarelser, ikke på første blok:
              // omordning inden for segmentet skal ikke remounte fladen (scenarie 37).
              <div key={`besvarelse-${alle.filter((x) => x.slags === 'besvarelse').indexOf(segment)}`} className="chat-flow-answer-text" data-segment="besvarelse" data-gruppe={segment.gruppeId} data-content-id={segment.blokke[0]?.type === 'text' ? segment.blokke[0].blokId : undefined}>
                {tegnBlokke(segment.blokke, turenKoerer)}
              </div>
            ) : segment.blokke.some(block => block.type === 'tool_use' && block.registeredPresentation) ? (
              <Fragment key={segment.nøgle}>
                <RegisteredPresentations blocks={segment.blokke} />
                {efterSegmenter.includes(segment) ? (
                  <div className="chat-flow-runde" data-segment="runde" data-plassering="efter"
                    aria-hidden={!turenKoerer && !aaben} {...(turenKoerer || aaben ? {} : { inert: true })}>
                    <div className="chat-flow-runde-indhold rv-code-look raekkevisning">
                      <Arbejdsforloeb blocks={segment.blokke.filter(block => !(block.type === 'tool_use' && block.registeredPresentation))}
                        streaming={turenKoerer} hale={turenKoerer} rundeEtiketter={alleRundeEtiketter} tankeResumeer={tankeResumeer}
                        beskedId={beskedId} config={config} aktivLinje={turenKoerer && lastPresentedSegment === segment} aktivRundeKey={projektion.activeRoundKey}
                        workingStep={lastPresentedSegment === segment ? rundensWorkingStep : null} turSekunder={sekunder} />
                    </div>
                  </div>
                ) : null}
              </Fragment>
            ) : efterSegmenter.includes(segment) ? (
              // `live` mens turen kører, `aaben`/`kollapset` bagefter — foldetilstanden
              // styrer KUN synlighed og animation af den plads runden allerede har.
              <div key={segment.nøgle} className="chat-flow-runde" data-segment="runde" data-plassering="efter" data-segment-id={segment.id} data-gruppe={segment.gruppeId}
                data-levetid={turenKoerer ? 'live' : aaben ? 'aaben' : 'kollapset'}
                aria-hidden={!turenKoerer && !aaben}
                {...(turenKoerer || aaben ? {} : { inert: true })}>
                <div className="chat-flow-runde-indhold rv-code-look raekkevisning">
                  {/* The current late round owns its live line in place. */}
                  <Arbejdsforloeb blocks={segment.blokke.filter((block) => !(block.type === 'tool_use' && block.registeredPresentation))} streaming={turenKoerer} hale={turenKoerer}
                    rundeEtiketter={alleRundeEtiketter} tankeResumeer={tankeResumeer}
                    beskedId={beskedId} config={config}
                    aktivLinje={turenKoerer && lastPresentedSegment === segment} aktivRundeKey={projektion.activeRoundKey}
                    workingStep={lastPresentedSegment === segment ? rundensWorkingStep : null} turSekunder={sekunder} />
                </div>
              </div>
            ) : null)}
        </div>

      ) : null}

    </div>
    </FladeDeferredTurnContext.Provider>
    </FladePraesentationContext.Provider>
    </FladeApiContext.Provider>
    </FladeKontrolContext.Provider>
  )
}
