import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ApiConfig } from '../../lib/api'
import { deriveChatFlow } from '../../lib/chatFlowModel'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { StreamStatus } from '../../lib/streamReducer'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import { useFoldHukommelse } from '../../lib/foldHukommelse'
import { useTurSekunder } from '../../lib/turTid'
import { usePacingWorkLine } from '../../lib/usePacingWorkLine'
import '../../styles/chat-flow.css'
import { Arbejdsforloeb } from './RaekkeTranskript'
import { codeVisibleBlocks, codeAnswerStarted } from '../../lib/codeTurnPresentation'
import { BlocksRenderer } from './BlocksRenderer'
import { JarvisRing } from '../shell/JarvisRing'
import { SynteseLinje } from './LabelSkift'
import { TitelCrossfade, TurHoved } from './TurHoved'
import { FladeApiContext, FladeKontrolContext, FladePraesentationContext } from './NativeRichBlock'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import { udførDeferredTool } from '../../lib/fladeHandling'
import { RullendeTokens } from '../feedback/RullendeTal'

export interface ChatFlowPresentationProps {
  blocks: ContentBlock[]
  mode: 'living' | 'calm'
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

function samletSvarMarkdown(blocks: ContentBlock[]): ContentBlock[] {
  const samlet: ContentBlock[] = []
  for (const raw of blocks) {
    // Placeringsmarkøren er et kontroltegn, ikke indhold (9/12-2026). Serveren
    // splitter tekstblokken og monterer fladen dér (`_monter_paa_plads`), så i
    // den persisterede visning findes den ikke. Under streamen gør den — og
    // dér må den ikke stå rå i prosaen.
    const block = raw.type === 'text'
      ? { ...raw, text: udenPladsMarkoer(raw.text) }
      : raw
    const previous = samlet.at(-1)
    // HVERT LEVERINGSLOEFTE ER SIT DOKUMENT (28/11-2026). En delvis besvarelse
    // og den terminale levering maa ikke dele blok: smeltes de, staar den
    // gamle tekst inde i den nye bloks plads og laeses som svaret.
    if (block.type === 'text' && previous?.type === 'text'
      && (block.delivery ?? null) === (previous.delivery ?? null)) {
      samlet[samlet.length - 1] = { ...previous, text: previous.text + block.text }
    } else {
      samlet.push(block)
    }
  }
  return samlet
}

export function ChatFlowPresentation({
  blocks,
  mode,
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
  rundeEtiketter,
  tankeResumeer,
  beskedId,
  sessionId,
  config,
  onWorkExpanded,
  paceFinalAnswer = false,
  flushFinalAnswer = false,
  onAnswerPaced,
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
  const explicitProtocol = blocks.some((b) => b?.type === 'text' && b.code_answer_protocol === 1)
  const pacedBlocks = explicitProtocol ? codeVisibleBlocks(blocks, paced) : paced
  const targetSvar = blocks.flatMap((block) => block && block.type === 'text' ? [block.text] : []).join('')
  const vistSvar = pacedBlocks.flatMap((block) => block && block.type === 'text' ? [block.text] : []).join('')
  const svarFaerdigPacet = targetSvar.length > 0 && targetSvar === vistSvar
  const shownAnswerStarted = explicitProtocol ? codeAnswerStarted(pacedBlocks) : finalAnswerStarted
  const model = deriveChatFlow({
    blocks: pacedBlocks,
    workingStep,
    rundeEtiketter,
    tankeResumeer,
    finalAnswerStarted: shownAnswerStarted,
    status,
    arbejdeEfterSvar,
  })
  const targetModel = deriveChatFlow({
    blocks,
    workingStep,
    rundeEtiketter,
    tankeResumeer,
    finalAnswerStarted,
    status,
    arbejdeEfterSvar,
  })
  const confirmedRef = useRef<{ runKey: string; texts: string[] }>({ runKey: '', texts: [] })
  // Nøglen er TUREN, ikke runnet (26/11-2026). `runId` skifter ved hvert
  // follow-up-run, så de bekræftede tekster blev nulstillet midt i turen — og
  // så forsvandt en syntese der allerede stod på skærmen. `turId` er stabil
  // gennem alle rundens frames; persisterede ture falder tilbage på `runId`.
  const runKey = turId ?? runId ?? '__historical-message__'
  const priorConfirmed = confirmedRef.current.runKey === runKey ? confirmedRef.current.texts : []
  let confirmedTexts = priorConfirmed
  if (finalAnswerStarted) {
    confirmedTexts = [...priorConfirmed]
    for (const block of targetModel.finalBlocks) {
      if (block.type !== 'text' || !block.text) continue
      const related = confirmedTexts.findIndex((text) => text.startsWith(block.text) || block.text.startsWith(text))
      if (related < 0) confirmedTexts.push(block.text)
      else if (block.text.length > confirmedTexts[related]!.length) confirmedTexts[related] = block.text
    }
    confirmedRef.current = { runKey, texts: confirmedTexts }
  } else if (confirmedRef.current.runKey !== runKey) {
    confirmedRef.current = { runKey, texts: [] }
  }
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
  // Uden runder er der ingen fold at gemme syntesen i.
  //
  // MÅLT 14/11/2026 i Chromium: da hovedet blev fjernet, forsvandt syntesen
  // «Lad mig se på det.» HELT fra DOM'en — den lå kun i gruppen under hovedet,
  // og gruppen forsvinder sammen med det. Uden runder er syntesen ikke en
  // arbejdsdetalje; den er en del af svaret og hører i svar-lanen, foran det.
  //
  // MEN kun når den levende visning er forbi: mens turen kører og slutsvaret
  // ikke er begyndt, står syntesen i gruppen som `chat-flow-live-synthesis`.
  // Flyttede jeg den samtidig, ville den stå to steder.
  //
  // Tænkeblokken følger IKKE med (rettet 14/11-2026, Bjørn: «hvorfor viser den
  // tænke blokken?»). Første udgave flyttede den til svar-lanen sammen med
  // syntesen, fordi den forsvandt fra DOM'en da hovedet blev fjernet. Det var
  // forkert: tænkeblokken er min monolog, ikke en del af svaret. Uden runder er
  // der ingen fold at lægge den i, og så skal den ikke vises — ikke flyttes ind
  // i beskeden. Kun syntesen er mellemtekst der hører til brugeren.
  const syntesenVisesLevende = streaming && !finalAnswerStarted
  const udenArbejde = (harRunder || syntesenVisesLevende)
    ? []
    : model.workBlocks.filter((block) =>
        block.type === 'text' && block.text.trim().length > 0)
  // Flyttede blokke må ikke også stå i arbejdsvisningen — samme regel som
  // `retainedWork` bruger for de bekræftede tekster: ét sted, aldrig to.
  const flyttedeTekster = new Set(
    udenArbejde.flatMap((block) => (block.type === 'text' ? [block.text] : [])),
  )
  const erFlyttetTilSvar = (block: ContentBlock): boolean =>
    block.type === 'text' && flyttedeTekster.has(block.text)
  const retainedWork = (finalAnswerStarted && confirmedTexts.length > 0
    ? model.workBlocks.filter((block) => block.type !== 'text'
        || !confirmedTexts.some((text) => text === block.text || text.startsWith(block.text) || block.text.startsWith(text)))
    : model.workBlocks).filter((block) => !erFlyttetTilSvar(block))
  // Et blokerende spørgsmål er ikke en arbejdsdetalje der må gemmes bag
  // turhovedets fold. Det er en samtalebesked med et svarfelt og skal stå
  // inline, synligt og tastaturtilgængeligt mens resten af arbejdet fortsat
  // kan være kompakt.
  const inlineQuestions = retainedWork.filter((block) =>
    block.type === 'tool_use' && block.name === 'pause_and_ask')
  // ── RUNDER EFTER BESVARELSEN — EGEN CONTAINER, EGEN LIVSCYKLUS ─────────
  //
  // Bjørn 27/11-2026: «Turhovedet, besvarelsen og runderne uden for hovedet
  // skal have hver deres uafhængige visuelle livscyklus i én stabil
  // dokumentstruktur.»
  //
  // Før var dette en BINÆR gren: så snart ét runde-segment lå efter
  // besvarelsen, skiftede hele besvarelsens indre struktur fra
  // `BlocksRenderer`s rod til `.chat-flow-segmenter`. Besvarelsen blev dermed
  // remountet — og det er det blink brugeren ser. Animationerne dækkede over
  // det i stedet for at fjerne det.
  //
  // Nu bærer `plassering` (fra `chatFlowModel`) hele sondringen, og der er
  // ingen gren: besvarelsen er ALTID `BlocksRenderer` i `.chat-flow-answer`,
  // og hale-runderne er ALTID deres egne containere under den. En runde der
  // ankommer efter svaret tilføjes under besvarelsen — den flytter intet.
  //
  // `HALEBLOKKE_UDEN_RUNDE` bevares: `progress` samles sidst i `content_json`
  // ved persistens, og en umatchet `approval` lægges sidst af `indsaetVedKald`.
  // Ingen af dem er en ny runde, så et segment der KUN består af dem må ikke
  // blive en synlig container.
  const HALEBLOKKE_UDEN_RUNDE = new Set<ContentBlock['type']>(['progress', 'approval'])
  const efterSegmenter = model.segmenter.filter((segment) =>
    segment.slags === 'runde'
    && segment.plassering === 'efter'
    && segment.blokke.some((block) => !HALEBLOKKE_UDEN_RUNDE.has(block.type)))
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
  // `opdelArbejdsrunder` smeltede den sammen med de tidlige runder: ved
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
  const foldWork = retainedWork.filter((block) =>
    (block.type !== 'tool_use' || block.name !== 'pause_and_ask')
    && !efterBlokke.has(block))
  // Bjørn 20/10-2026: «det hurtige svar skal aldrig vises».
  //
  // `confirmedTexts` er den RÅ tekst fra serveren. Da den blev lagt foran
  // `model.finalBlocks`, stod hele svaret på skærmen i samme frame som turen
  // vendte tilbage til værktøjsarbejde — mens pacen stadig var på de første
  // tegn. Målt: 102 tegn vist mod 2 pacede.
  //
  // De bekræftede tekster findes OGSÅ i `model.workBlocks`, som er PACET.
  // Vi henter dem der i stedet: samme tekster, samme ur, og ingen upacet vej
  // ind i svar-lanen. `retainedWork` filtrerer præcis de samme blokke ud af
  // arbejdsvisningen, så teksten vises ét sted — aldrig to.
  const restoredText = finalAnswerStarted
    ? model.workBlocks.filter((block): block is Extract<ContentBlock, { type: 'text' }> =>
        block.type === 'text'
        && block.text.length > 0
        && confirmedTexts.some((text) => text === block.text
          || text.startsWith(block.text)
          || block.text.startsWith(text)))
    : []
  const answerBlocks = [...udenArbejde, ...restoredText, ...model.finalBlocks]
  const answer = samletSvarMarkdown(answerBlocks)

  // Bjørn 29/10-2026: «det bør kun tilføjes naturligt i enden af pacen altså
  // ikk før pacen er slut med en levende forlængning? fade eller sådan noget?»
  //
  // Widgetten er en leverance og hører i bunden (se `leveranceIBunden`), men
  // den skal ikke dukke op MIDT i pacen: den ankommer først når svaret er
  // rullet færdigt. Imens står en PLACEHOLDER med reserveret højde, så det er
  // widgetten der fader ind — ikke layoutet der hopper.
  //
  // `paceFinalAnswer` er kun sat i de flows der pacer svaret. Uden den var
  // gaten falsk fra første frame, og en leverance der ankom MIDT i en
  // arbejdsrunde blev tegnet med det samme.
  //
  // FASEN er derfor den egentlige port (Bjørn 8/12-2026): `finalAnswerStarted`
  // kommer fra serverens `final_answer_start` (`visible_runs_sse_v2.py`), som
  // kun udsendes fra et runtime-løfte — ikke fra et klient-gæt om at jeg er
  // færdig. Persisterede ture (`status !== 'active'`) har ingen fase, men er
  // terminale og viser straks. Pacen bevares som EKSTRA forsinkelse oven på
  // fasen: begge skal falde.
  //
  // To rettelser målt 8/12-2026 (GPT, efterprøvet mod koden):
  //
  // 1. `status !== 'working'` alene var forkert. `interrupted` og `error` er
  //    OGSÅ «ikke working», så en afbrudt eller fejlet tur frigav præsentationen
  //    automatisk — uden at noget svar nogensinde blev afleveret. En død tur
  //    leverer ikke; dens flade vises mærket `afbrudt`, ikke som leverance.
  // 2. Leverance var `text/html` alene. Et genereret billede, en video eller en
  //    PDF er samme slags præsentation og faldt igennem gaten, så den blev
  //    tegnet midt i arbejdsrunden. Definitionen er nu «genereret præsentation
  //    med en vedhæftning», uanset medietype.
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
  const synligeSvar = venterPaaLeverance ? answer.filter((block) => !erLeverance(block)) : answer
  // STABIL BLOKIDENTITET (28/11/2026). Hver leverance er sin egen
  // container med `blokId` som noegle — den uforanderlige identitet
  // runtime stempler. En delvis besvarelse beholder dermed sin node naar
  // den terminale levering ankommer, i stedet for at blive revet ned.
  const svarDokumenter: Array<{ noegle: string; blokke: ContentBlock[] }> = []
  for (const block of synligeSvar) {
    const sidste = svarDokumenter.at(-1)
    const forrige = sidste?.blokke[sidste.blokke.length - 1]
    const sammeDokument = !!sidste && (block.type !== 'text' || forrige?.type !== 'text'
      || (forrige.delivery ?? null) === (block.delivery ?? null))
    if (sammeDokument) sidste.blokke.push(block)
    else svarDokumenter.push({
      noegle: (block.type === 'text' && block.blokId) || `dok-${svarDokumenter.length}`,
      blokke: [block],
    })
  }
  const ventendeLeverancer = venterPaaLeverance ? answer.filter(erLeverance) : []
  // LEVERANCEN PÅ SIN EGEN PLADS (8/12-2026).
  //
  // Rækkemodellen løfter allerede enhver mediefil ind i svar-lanen dér hvor
  // den blev skabt (`rolleFor` i `chatFlowModel`: `isDelivery → 'besvarelse'`),
  // så rækkefølgen «tekst, flade, tekst» FINDES i både `answer` og
  // `segment.blokke`. Men komponenten filtrerede leverancen ud to steder og
  // genopstillede alle leverancer i én bundblok, så modellens rækkefølge
  // aldrig blev brugt i denne rendervej (GPT, målt 8/12-2026).
  //
  // Her deles listen i sammenhængende grupper: tekst renderes som før, og en
  // gruppe leverancer får sin egen container på den plads den stod. Det er
  // stadig ÉN container pr. sammenhængende leverance, så «vist præcis ét
  // sted» kan måles som før (29/10-2026). Nøglen er gruppens indeks: en ny
  // leverance får en ny nøgle og fader ind, mens paceren rykker i teksten
  // ovenover uden at røre containeren.
  const tegnBlokke = (blokke: ContentBlock[], hale = false) => {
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
          <BlocksRenderer blocks={gruppe.blokke} density={density} streaming={streaming}
            beskedId={beskedId} config={config} />
        </div>
      ))
      : (
        <BlocksRenderer key={`tekst-${i}`} blocks={gruppe.blokke} density={density}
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
    if (!paceFinalAnswer || !svarFaerdigPacet || streaming || arbejdeEfterSvar) return
    onAnswerPacedRef.current?.()
  }, [paceFinalAnswer, svarFaerdigPacet, streaming, arbejdeEfterSvar, efterSegmenter.length])
  // «Aktiv» er arbejdsfasen: Jarvis kører og har ikke begyndt at svare endnu.
  // Uden for den er turen enten afsluttet eller svaret er begyndt — og så
  // klapper hovedet sammen og arbejdet lægger sig som detaljer.
  // «Aktiv» betyder «turen kører og rundelinjen er dens ansigt». Den må ikke
  // kræve `!finalAnswerStarted`: med «gem turhoved til det foldes» (14/11-2026)
  // findes hovedet ikke før turen er slut, så rundelinjen skal blive stående
  // gennem slutsvaret. Målt: uden denne gren faldt `arbejdeAabent` tilbage på
  // `aaben` = true, og arbejdsdetaljerne overtog pladsen mens turen kørte.
  const aktiv = streaming || arbejdeEfterSvar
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
  const pacingManglerChat = targetSvar.length > 0 && targetSvar !== vistSvar
  const synteseSkrivesChat = vistSvar.trim().length > 0
    && (pacingManglerChat || (aktiv && sidsteErTekstChat))
  const skjulAktivRunde = usePacingWorkLine(synteseSkrivesChat)
  const activeLine = mode === 'calm'
    ? model.calmStatus
    : model.visibleSynthesis.at(-1)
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
    if (mode !== 'living') return null
    for (let i = model.workBlocks.length - 1; i >= 0; i--) {
      const blok = model.workBlocks[i]
      if (blok && blok.type === 'text' && blok.text.trim()) {
        return { tekst: blok.text.trim(), noegle: i }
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
    if (explicitProtocol || !finalAnswerStarted) return null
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
  // Hovedet bliver stående gennem HELE turen — også mens slutsvaret rulles ud
  // efter `message_stop`.
  //
  // 29/10-2026 fjernede jeg det i pace-vinduet (`pacerSvar`), fordi Bjørn
  // beskrev at «pacen kører først inde i hoved». Det var den forkerte læsning
  // af symptomet: teksten lå dengang i ARBEJDSVISNINGEN under hovedet, fordi
  // de bekræftede tekster blev hentet fra de RÅ blokke. Den vej er lukket
  // siden — `restoredText` henter dem fra de PACEDE arbejdsblokke og lægger
  // dem i svar-lanen, og `retainedWork` filtrerer præcis de samme blokke ud af
  // arbejdet. Så pacen ruller allerede UDEN FOR hovedet.
  //
  // Målt 30/10-2026 (Bjørn: «nu forsvinder turhoved og skill linjen indtil
  // svaret er færdig»): gaten fjernede ikke et problem, den fjernede turens
  // skillestreg midt i turen. `.rv-tur` var væk fra DOM'en gennem hele
  // pace-vinduet og dukkede først op da svaret var færdigt. Hovedet er turens
  // vandrette streg — det er dét der fortæller at turen er én tur — så det må
  // ikke forsvinde mens turen stadig løber.
  //
  // Foldet er lukket under pacen (`arbejdeKoerer` er falsk når `streaming` er
  // falsk), så hovedet står som en stille streg over et svar der skriver sig.
  //
  // MED runder: uændret — hovedet bliver stående gennem hele turen, også mens
  // slutsvaret rulles ud, fordi der ER arbejde at folde ud og en varighed at vise.
  //
  // UDEN runder: kun mens turen kører og slutsvaret ikke er begyndt. `streaming`
  // er nødvendig i den gren — `finalAnswerStarted` er `false` som default for
  // persisterede ture, så uden den ville historikkens direkte svar få et hoved
  // de aldrig havde.
  // OVERLEVERINGEN (Bjørn 14/11-2026): «turhoved skjules, og kun den aktive
  // rundelinje vises indtil den skifter position til under den første syntese
  // eller besked, og så når rundelinjen forsvinder morpher turhoved — som har
  // kørt hele tiden — ind».
  //
  // Uden runder er hovedet under streamen en død etiket: der er intet at
  // folde ud, og det eneste den bærer — uret — står også i rundelinjen. Så
  // rundelinjen er turens ansigt indtil svaret begynder; derefter tager
  // hovedet over med den varighed der blev optjent undervejs. Fordi uret har
  // talt hele tiden, er der intet der starter op ved skiftet — det er dét der
  // gør overgangen uden hop.
  //
  // VENDT 14/11-2026, anden gang samme dag: formiddagens regel var at hovedet
  // helt FORSVANDT når svaret begyndte. Den var rigtig så længe der ikke var
  // noget at overlevere TIL, men med rundelinjen som turens ansigt er der en
  // naturlig arvtager — og et «Tænkte 8s» der først dukker op ved svarets
  // start fortæller hvad turen kostede, ikke hvad der sker nu. Det er derfor
  // det kun er den LEVENDE tur der morpher ind; en persisteret tur uden
  // runder viser stadig intet hoved, for dér ville tallet stå stille på noget
  // der allerede er sket.
  // VENDT 14/11-2026, tredje gang samme dag (Bjørn): «skal vi gemme turhoved
  // til det foldes? og lade den aktive rundelinje trække det levende indtil
  // hoved foldes?»
  //
  // De to første regler var begge halve. Den første lod hovedet forsvinde når
  // svaret begyndte — så var der intet at overlevere til. Den anden lod det
  // morphe ind ved `finalAnswerStarted` — men dér er turen ikke slut, og
  // hovedet stod dermed som en etiket over et svar der stadig skrev sig, mens
  // rundelinjen under det sagde nogenlunde det samme.
  //
  // Den tredje regel er den ene: hovedet er et RESULTAT, ikke en status. Det
  // findes først når turen er slut — når folden lukker (`arbejdeKoerer` falsk).
  // Indtil da er rundelinjen turens ansigt, og den bærer uret, så intet tal
  // går tabt ved skiftet. Fire grene bliver til én.
  // ÉN regel (Bjørn 14/11-2026): «lad turhoved være som det er, gør det usynlig
  // til hoved folder og slut beskeden sker». Hovedet er turens RESULTAT, ikke
  // en status — det findes først når turen er slut. Persisteret historik uden
  // runder får intet hoved: dér ville tallet stå stille på noget der allerede
  // er sket.
  // «Turen lever» og «hvad laver hovedet» er TO spørgsmål, og de må ikke
  // besvares af samme boolean. Hovedet står gennem hele turen — også mens
  // svaret skrives, hvor tilstanden er `formidlet` og ikke `aktiv`. Blandede
  // man dem, forsvandt hovedet i det vindue (målt 18/11-2026).
  const turenKoerer = streaming || arbejdeEfterSvar || (paceFinalAnswer && !svarFaerdigPacet)

  // LIVSCYKLUSSEN: live → kollapset → unmount (Bjørn 27/11-2026).
  //
  // «Containeren skal først afmonteres efter den afsluttede transition, uden et
  // efterfølgende layout-hop.»
  //
  // `kollapset` er ikke en slutning, men et OVERGANGSTRIN: rækken går til 0fr
  // og gap'et neutraliseres over `--fold-varighed` (300ms). Først når det ur er
  // gået, må noden fjernes — på det tidspunkt optager den nul plads, så
  // fjernelsen ændrer ikke layoutet. Sætter man `display: none` mens
  // transitionen kører, er der intet at animere, og så hopper det.
  //
  // Uret armes når turen bliver terminal, og RYDDES hvis den genoptages (et nyt
  // run i samme tur): ellers ville en container der lige var på vej ud blive
  // fjernet midt i en tur der stadig kører.
  // AFMONTERINGEN ER PER CONTAINER, IKKE PER KOMPONENT (GPT, 27/11-2026:
  // «Han bruger én fælles reference … Når dens transition afsluttes, sættes
  // den fælles `afmonteret`-tilstand, og alle rundecontainere fjernes.»)
  //
  // MÅLT 27/11-2026 i Chromium med to selvstændige runde-containere: begge
  // forsvandt efter 303 ms — SAMTIDIGT. Det er den fælles boolean. Det ser
  // rigtigt ud så længe alle transitions starter og slutter i takt, men det er
  // ikke en garanti: en container der kollapser senere (fx fordi dens indhold
  // er højere, eller fordi den blev tilføjet midt i forløbet) ville blive
  // fjernet før dens egen transition var færdig — og dét er præcis det
  // layout-hop kommentaren ovenfor forbyder.
  //
  // Tilstanden er derfor et SÆT af segment-id'er: hver container melder sig
  // selv færdig, når dens EGEN `transitionend` fyrer.
  const [afmonterede, setAfmonterede] = useState<ReadonlySet<string>>(() => new Set())
  const kollapsRefs = useRef(new Map<string, HTMLDivElement>())
  // Begge er nøglet på `segment.nøgle` — SAMME identitet som React-key. Med
  // kilde-id'et (`segment.id`) kunne containeren overleve et skift, mens folden
  // glemte at den var afmonteret.
  const markérAfmonteret = useCallback((noegle: string) => {
    setAfmonterede((forrige) => {
      if (forrige.has(noegle)) return forrige
      const naeste = new Set(forrige)
      naeste.add(noegle)
      return naeste
    })
  }, [])
  useEffect(() => {
    // Et ÅBENT hoved ejer kronologien: så må intet i halen afmonteres. Uden
    // denne gren blev en container der allerede var `unmount`et aldrig
    // genskabt da folden åbnede — den var væk for altid (målt 27/11-2026).
    if (turenKoerer || aaben) {
      setAfmonterede((forrige) => (forrige.size === 0 ? forrige : new Set()))
      return
    }
    // AFMONTERINGEN FØLGER TRANSITIONEN, IKKE ET GÆT (GPT, 27/11-2026:
    // «Afmonteringens ur er hardcodet … CSS og JavaScript har stadig hver
    // deres ur.»)
    //
    // Før stod der `setTimeout(…, 300)` — et JS-tal der SPEJLEDE
    // `--dur-sheet`. To ure der beskriver den samme varighed divergerer den
    // dag nogen justerer tokenet, og fejlen ville være usynlig: noden ville
    // bare forsvinde midt i en transition der stadig kørte.
    //
    // Nu lyttes på den FAKTISKE `transitionend` fra HVER kollaps-wrapper. Den
    // fyrer når browseren er færdig — uanset varighed, kurve og om brugeren
    // har `prefers-reduced-motion` (hvor transitionen er slået af og
    // hændelsen derfor aldrig kommer; derfor fallback-uret).
    //
    // FALLBACK: en afbrudt transition (turen genoptages, eller elementet
    // fjernes fra DOM'en af en anden grund) fyrer ingen `transitionend`. Uden
    // et loft ville containeren blive stående for evigt. Loftet er derfor
    // kun et sikkerhedsnet, ikke uret — og det er PER container, så én der
    // hænger ikke trækker de andre med.
    const lyttere: Array<() => void> = []
    const lofter: Array<ReturnType<typeof setTimeout>> = []
    for (const [noegle, node] of kollapsRefs.current) {
      let færdig = false
      const afslut = () => {
        if (færdig) return
        færdig = true
        markérAfmonteret(noegle)
      }
      const påTransition = (e: TransitionEvent) => {
        // Kun wrapperens EGEN højde-transition — børnenes transitions bobler
        // op og må ikke afmontere containeren midt i noget andet.
        if (e.target === node && e.propertyName === 'grid-template-rows') afslut()
      }
      node.addEventListener('transitionend', påTransition)
      lyttere.push(() => node.removeEventListener('transitionend', påTransition))
      lofter.push(setTimeout(afslut, 1200))
    }
    return () => {
      lyttere.forEach((fjern) => fjern())
      lofter.forEach((loft) => clearTimeout(loft))
    }
  }, [turenKoerer, markérAfmonteret])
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
  const visTurhoved = turenKoerer
    || harRunder
    || model.hovedTilstand === 'afbrudt'
    || model.hovedTilstand === 'fejlet'
  // Mens turen kører, er rundelinjen turens ansigt. Den ejer sin EGEN gate:
  // lå den inde i hovedets fragment, forsvandt den sammen med det hoved den
  // skulle overlevere til (målt 14/11-2026: `.rv-tur` var barn af samme gren,
  // og hele fragmentet var betinget af `visTurhoved`).
  const visArbejdsgruppe = turenKoerer || harRunder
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
  const [aabenManuelt, setAabenManuelt] = useFoldHukommelse(runId ?? beskedId)
  // Låsen beskyttede SVARET, og 14/11-2026 blev folden bundet til TUREN fordi
  // hovedet dengang ikke fandtes under streamen: lukkede gruppen ved slutsvaret,
  // forsvandt både rundelinje og ur (målt: `data-aaben=false`).
  //
  // Den begrundelse er væk 18/11-2026, hvor hovedet findes hele turen — og
  // Bjørn 27/11-2026 kræver det modsatte: «foldet skete stadig ikk før slut
  // beskeden». Folden hører til svarets BEGYNDELSE, ikke turens afslutning.
  // Rundelinjen forsvinder ikke med den: den vises netop når folden er lukket
  // (se `!arbejdeAabent`-grenen nedenfor).
  const arbejdeKoerer = streaming || arbejdeEfterSvar
  // FOLDEN LUKKER FØR DEN EKSTRA RUNDE (Bjørn 27/11-2026): «du skal folde
  // hoved før du køre den extra runde».
  //
  // `aaben` fulgte `arbejdeKoerer`, og `arbejdeKoerer` er også sand i
  // follow-up-vinduet. Så i det øjeblik den ekstra runde ankom, blev `aaben`
  // sand og hovedet foldede UD igen — og foldede først sammen da HELE turen
  // sluttede. Målt: brugeren skulle folde hovedet manuelt sammen for at se
  // den ekstra runde og slutbeskeden.
  //
  // Folden hører til den FØRSTE del af turen: den lukker når slutsvaret er
  // skrevet. Arbejde der ankommer EFTER svaret er ikke en genåbning af
  // hovedet — det har sin egen container under besvarelsen
  // (`[data-runder-efter]`), med sin egen levetid.
  //
  // `arbejdeKoerer` er UÆNDRET: uret og «kører»-markøren skal stadig vise at
  // der arbejdes. Det er kun foldens tilstand der ikke må følge den.
  //
  // MEN kun når hale-containeren FAKTISK ejer arbejdet. Findes der ingen
  // besvarelse at lægge runden under, bliver dens segment `'foer'` og ligger
  // i folden — og så ville et lukket hoved gøre arbejdet usynligt alle steder.
  const haleEjerArbejdet = arbejdeEfterSvar && efterSegmenter.length > 0
  // FOLDEN LUKKER NÅR SLUTSVARET BEGYNDER (Bjørn 27/11-2026: «foldet skete
  // stadig ikk før slut beskeden»).
  //
  // `streaming` er sand gennem HELE turen — også mens slutsvaret skrives. Den
  // forrige gate (`streaming && !haleEjerArbejdet`) holdt derfor hovedet åbent
  // indtil `message_stop`, altså til efter svaret. Folden kom baglæns.
  //
  // UNDTAGELSEN VAR SELV FEJLEN (målt 27/11-2026). Den lød
  // `arbejdeEfterSvar && !haleEjerArbejdet`, men `arbejdeEfterSvar` bliver
  // sand allerede ved det FØRSTE `run_frame` efter `svarLaast` — altså i det
  // øjeblik slutsvaret begynder, længe før nogen hale-container findes. Så
  // undtagelsen var sand gennem hele slutsvaret og holdt hovedet åbent: den
  // «beskyttelse» jeg byggede, var den mekanisme der blokerede folden.
  //
  // Den ægte betingelse er ikke flaget, men om der findes arbejde der reelt
  // ikke kan vises andre steder. To tilfælde:
  //
  //  1. Der findes INGEN besvarelse. Så ligger runde-arbejdet i folden, og et
  //     lukket hoved ville gøre det usynligt alle steder (`svarLaast.test.tsx`
  //     værner præcis dette: `blocks=[summary]` uden besvarelse).
  //  2. Der findes arbejde EFTER besvarelsen som hverken er lagt i
  //     hale-containeren eller vist i besvarelsen.
  //
  // Arbejde FØR besvarelsen hører i folden og er synligt via rundelinjen — det
  // er ikke en grund til at holde hovedet åbent.
  const harBesvarelse = model.segmenter.some((segment) => segment.slags === 'besvarelse')
  const arbejdeUdenContainer = arbejdeEfterSvar
    && !haleEjerArbejdet
    && (!harBesvarelse || model.segmenter.some((segment) =>
      segment.slags === 'runde'
      && segment.plassering === 'efter'
      && segment.blokke.some((block) => block.type !== 'text' && block.type !== 'thinking')))
  // ── Folden lukker på ANKOMST, ikke på pace (Bjørn 28/11-2026) ──────────
  //
  // Her stod `!svarFaerdigPacet` og `!shownAnswerStarted`, hvor
  // `shownAnswerStarted` læser `pacedBlocks`. Begge er pacerens ur, så
  // fold-animationen ventede på at paceren indhentede slutsvaret — og paceren
  // skrev dermed bag en åben fold. Bjørns kontrakt er den modsatte: foldet er
  // en visuel animation, det skal ikke styre paceren og paceren skal ikke
  // styre foldet. Fold-animationen skal begynde FØR eller SAMTIDIG med
  // slutbeskedens pacing.
  //
  // Signalet er den VISTE liste, ikke kilden (Bjørn 9/12-2026). Her stod
  // `codeAnswerStarted(blocks)`. Målt i harnessen: folden kollapsede 83 ms
  // FØR den aktive linje var afleveret i code mode — og tidligere i chat mode,
  // hvor pacen er langsommere. Kommentaren ovenfor (28/11) valgte kilden for
  // at paceren ikke skulle skrive bag en ÅBEN fold; det problem sad i
  // `svarFaerdigPacet` (hele svaret færdigpacet), ikke i at læse den pacede
  // liste. `arbejdeUdenContainer` holder stadig folden åben når der er arbejde
  // uden container.
  const answerStartedSynligt = explicitProtocol
    ? codeAnswerStarted(pacedBlocks)
    : (finalAnswerStarted || harBesvarelse)
  const aaben = aabenManuelt ?? ((streaming || (explicitProtocol && !answerStartedSynligt))
    && (!answerStartedSynligt || (!explicitProtocol && arbejdeUdenContainer)))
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
  const arbejdeAabent = aktiv ? aabenManuelt === true : aaben
  // Once revealed, retain the details through the outer fold's transition.
  const detailsRunRef = useRef<string | null>(null)
  if (arbejdeAabent) detailsRunRef.current = runKey
  const detailsMounted = arbejdeAabent || !turenKoerer || detailsRunRef.current === runKey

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
    <div className="chat-flow" data-chat-flow-mode={mode}>
      {visTurhoved ? (
          <TurHoved
          skjult={!shownAnswerStarted && aaben && (streaming || (explicitProtocol && !svarFaerdigPacet))}
            aaben={aaben}
            foldbar={harArbejde}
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
            {harArbejde || turenKoerer || levendeSyntese || model.arbejdsTilstand === 'placeholder' ? (
              <div className={`chat-flow-activity chat-flow-activity--${mode} chat-flow-activity--motion-safe`}
                data-testid="chat-flow-activity" role="status" aria-live="polite" aria-atomic="true"
                aria-label={[activeSynthesis, rundeTekst].filter(Boolean).join('. ')}>
                {/* MÅLT 14/11-2026: hele denne blok var betinget af
                    `!arbejdeAabent`, så fold-pilen forsvandt i samme frame som
                    man foldede ud — der var ingen vej tilbage. Syntesen og
                    rundelinjen skal stadig vige for den udfoldede kronologi,
                    men FOLD-KNAPPEN må ikke forsvinde med dem. */}
                {!arbejdeAabent && levendeSyntese ? (
                  <div className="chat-flow-live-synthesis" data-testid="chat-flow-live-synthesis"
                    aria-hidden="true">
                    <SynteseLinje tekst={levendeSyntese.tekst} noegle={levendeSyntese.noegle} />
                  </div>
                ) : null}
                {!arbejdeAabent && (rundeTekst || turenKoerer || model.arbejdsTilstand === 'placeholder') ? (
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
                <Arbejdsforloeb blocks={foldWork} streaming={streaming}
                  rundeEtiketter={rundeEtiketter} beskedId={beskedId} config={config}
                  aktivLinje={arbejdeAabent} workingStep={workingStep} />
              </div>
            ) : null}
            </div>
          </div>
      ) : null}

      {inlineQuestions.length > 0 ? (
        <div className="chat-flow-inline-question">
          <BlocksRenderer blocks={inlineQuestions} density={density} streaming={streaming}
            beskedId={beskedId} config={config} />
        </div>
      ) : null}

      {/* ÉN STABIL DOKUMENTSTRUKTUR — NU UDEN GREN (Bjørn 27/11-2026).

          GPT's krav 26/11 var at undgå et dynamisk skift mellem gammel og ny
          renderer. Det blev løst halvt: `.chat-flow-answer` blev stabil, men
          dens DIREKTE BARN skiftede mellem `BlocksRenderer`s rod og
          `.chat-flow-segmenter` — så besvarelsen remountede alligevel.

          Bjørns dom 27/11: «Stop med at kompensere for strukturskiftet gennem
          animationer … hver deres uafhængige visuelle livscyklus i én stabil
          dokumentstruktur.» Derfor er grenen væk. Besvarelsen er ALTID denne
          ene `BlocksRenderer` i denne ene `.chat-flow-answer`, fra første tegn
          til turen er slut. En hale-runde tilføjes UNDER den — den flytter
          intet her. */}
      {explicitProtocol ? (
        <div className="chat-flow-answer chat-flow-answer--ordered">
          {model.segmenter.filter((segment) => segment.slags === 'besvarelse' || segment.plassering === 'efter')
            .map((segment) => segment.slags === 'besvarelse' ? (
              <div key={segment.nøgle} className="chat-flow-answer-text" data-segment="besvarelse" data-gruppe={segment.gruppeId}>
                {tegnBlokke(segment.blokke, turenKoerer)}
              </div>
            ) : efterSegmenter.includes(segment) ? (
              // `live` mens turen kører, `aaben`/`kollapset` bagefter — foldetilstanden
              // styrer KUN synlighed og animation af den plads runden allerede har.
              <div key={segment.nøgle} className="chat-flow-runde" data-segment="runde" data-plassering="efter" data-gruppe={segment.gruppeId}
                data-levetid={turenKoerer ? 'live' : aaben ? 'aaben' : 'kollapset'}
                aria-hidden={!turenKoerer && !aaben}
                {...(turenKoerer || aaben ? {} : { inert: true })}>
                <div className="chat-flow-runde-indhold rv-code-look raekkevisning">
                  {/* ARBEJDSRUNDER OGSÅ HER (6/12-2026). Bjørn: «Chat mode skal
                      bruge arbejdes runder i stedet for det der vises nu uden
                      for hoveds foldet … når hoved folder falder runderne
                      tilbage på den gamle visning».

                      Hale-runderne lå uden for folden og blev derfor rendret
                      med rå `BlocksRenderer` — den flade liste af kald. Inde i
                      folden gik de samme blokke gennem `Arbejdsforloeb`, som
                      samler dem i runder med synteser imellem. To visninger af
                      samme slags arbejde, og den ene var den gamle.

                      `aktivLinje={false}`: chat mode ejer sin EGEN aktive
                      rundelinje under turhovedet. Uden det ville den sidste
                      hale-runde også melde sig som aktiv, og der ville stå to
                      linjer med hver sin titel — den dobbelthed `aktivLinje`
                      blev indført for at fjerne (4/12-2026). */}
                  <Arbejdsforloeb blocks={segment.blokke} streaming={streaming} hale={turenKoerer}
                    rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer}
                    beskedId={beskedId} config={config} aktivLinje={false} codeLook />
                </div>
              </div>
            ) : null)}
        </div>
      ) : <>
      {synligeSvar.length > 0 ? (
        <div className="chat-flow-answer">
          {svarDokumenter.map((dok) => (
            <div key={dok.noegle} className="chat-flow-answer-text" data-content-id={dok.noegle}>
              {tegnBlokke(dok.blokke)}
            </div>
          ))}
        </div>
      ) : null}

      {/* RUNDER EFTER BESVARELSEN — EGEN LIVSCYKLUS, SAMME STRUKTUR.

          Hver runde er sin egen container med `nøgle` som key (se
          `saetNoegler`), så en reconnect der udfylder et hul eller en
          præpendering ikke river den ned. `data-levetid` bærer fasen:
          live → kollapset → unmount, præcis som før — men nu uden at nogen
          anden container skifter struktur for at gøre plads. */}
      {efterSegmenter.some((segment) => turenKoerer || aaben || !afmonterede.has(segment.nøgle)) ? (
        <div className="chat-flow-runder-efter" data-runder-efter>
          {efterSegmenter.map((segment) => {
            // FOLDET UD ÅBNER OGSÅ HALEN (målt 27/11-2026). Denne gren gik
            // `live → kollapset → unmount` og havde ingen `'aaben'`: når
            // hovedet blev foldet ud, blev de sene runder stående kollapsede,
            // så de aldrig «opstod på deres plads». Den ordnede gren havde
            // tilstanden hele vejen; den uordnede manglede den.
            const levetid = turenKoerer
              ? 'live'
              : aaben
                ? 'aaben'
                : afmonterede.has(segment.nøgle)
                  ? 'unmount'
                  : 'kollapset'
            if (levetid === 'unmount') return null
            return (
              <div
                key={segment.nøgle}
                ref={(node) => {
                  // Callback-ref PER segment: den registrerer sig selv i
                  // kortet, så effekten ovenfor kan lytte på netop denne
                  // containers transition. `null` betyder afmonteret.
                  if (node) kollapsRefs.current.set(segment.nøgle, node)
                  else kollapsRefs.current.delete(segment.nøgle)
                }}
                className="chat-flow-runde"
                data-segment="runde"
                data-plassering="efter"
                data-levetid={levetid}
                data-segment-id={segment.id}
                data-gruppe={segment.gruppeId}
              >
                {/* ÉN RÆKKE, IKKE SEKS (målt 27/11-2026 i Chromium).
                    `grid-template-rows: 1fr` gælder kun den FØRSTE række.
                    `BlocksRenderer` giver flere søskende, så seks værktøjskald
                    blev seks grid-børn og kun 1/6 af højden animerede. Med én
                    wrapper findes der præcis én række. */}
                <div className="chat-flow-runde-indhold rv-code-look raekkevisning">
                  {/* Samme rettelse som den ordnede gren ovenfor — se dens
                      kommentar. Den uordnede flade er den der faktisk bruges
                      for persisterede ture uden `code_answer_protocol`, så
                      uden denne gren var rettelsen usynlig i historikken. */}
                  <Arbejdsforloeb blocks={segment.blokke} streaming={streaming} hale={turenKoerer}
                    rundeEtiketter={rundeEtiketter} tankeResumeer={tankeResumeer}
                    beskedId={beskedId} config={config} aktivLinje={false} codeLook />
                </div>
              </div>
            )
          })}
        </div>
      ) : null}

      </>}

      {/* Leverancen (widgetten) ankommer EFTER pacen — ikke midt i den.
          Bjørn 29/10-2026: «det bør kun tilføjes naturligt i enden af pacen».
          Pladsen reserveres mens den venter, så det er widgetten der fader
          ind og ikke layoutet der hopper.

          Bundblokken er VÆK (8/12-2026). Den samlede alle leverancer nederst
          uanset hvor i turen de blev skabt, så rækkemodellens bevarede
          rækkefølge blev overskrevet på det sidste stykke. Leverancen tegnes
          nu af `tegnBlokke` på sin egen plads i svar-lanen; her står kun
          pladsreservationen tilbage. */}
      {ventendeLeverancer.length > 0 ? (
        <div className="chat-flow-leverance-plads" data-leverance-plads aria-hidden="true" />
      ) : null}
    </div>
    </FladeDeferredTurnContext.Provider>
    </FladePraesentationContext.Provider>
    </FladeApiContext.Provider>
    </FladeKontrolContext.Provider>
  )
}
