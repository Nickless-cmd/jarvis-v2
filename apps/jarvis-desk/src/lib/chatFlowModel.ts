import type { ContentBlock } from './sseProtocol'
import { answerBoundaryIndex, finishedAnswerIndex, hasRuntimeAnswerContract } from './codeTurnPresentation'
import type { StreamStatus } from './streamReducer'

export interface ChatFlowInput {
  blocks: readonly ContentBlock[]
  workingStep?: string | null
  rundeEtiketter?: Readonly<Record<string, string>>
  tankeResumeer?: Readonly<Record<string, string>>
  finalAnswerStarted: boolean
  status: StreamStatus
  /** Et nyt run arbejder EFTER svar-låsen. Uden dette felt ville modellen kun
   *  kende `status`, og et run mellem to streams ville se afsluttet ud mens
   *  hovedet skulle stå i `aktiv`. (18/11-2026) */
  arbejdeEfterSvar?: boolean
}

export type ChatFlowTerminalState = 'active' | 'completed' | 'interrupted' | 'failed'

/**
 * Arbejdets tilstand i turen — fire, ikke to.
 *
 * ## Hvorfor (14/11-2026)
 *
 * Arbejdsvisningen havde to tilstande: foldet ud eller foldet ind. Det er for
 * få til at svare på «hvad sker der nu», og derfor blev hver klage over fladen
 * løst med endnu en pacing-konstant i stedet for en tilstand. Seks konstanter
 * senere var grundlaget det samme.
 *
 * Bjørn undersøgte hvordan ChatGPTs app gør (hans research — ikke en kopi af
 * deres visuelle lag). Deres arbejdsrække har fire `ReasoningRowKind`:
 * `Summary`, `History`, `Active`, `Placeholder`, med fire tilsvarende
 * render-metoder. Pointen er ikke navnene, men at de er forskellige TING og
 * ikke varianter af det samme: en tom skal, en kørende aktivitet, et afsluttet
 * forløb og en opsummering opfører sig hver især forskelligt.
 *
 * Det er præcis den skelnen vi manglede. En tur der lige er startet (ingen
 * blokke endnu) blev vist som en tur uden arbejde — altså som ingenting.
 */
export type ArbejdsTilstand = 'placeholder' | 'active' | 'history' | 'summary'

/**
 * Turens hoved som fire tilstande — ikke en komponent med en fødsel og en død.
 *
 * ## Hvorfor de er eksplicitte (18/11-2026)
 *
 * MÅLT i ChatGPT-mobilens udpakkede `oai_reasoning`-modul
 * (`~/rea/reasoning/`, `ReasoningView.js`): deres hoved er ÉN komponent med
 * fire række-typer — `Summary`, `History`, `Active`, `Placeholder` — og
 * overgangen mellem dem er et `kind`-skift på en række der ALLEREDE står der.
 * Der findes ingen frame hvor turens ansigt er væk, fordi der ikke er noget
 * der monteres eller afmonteres.
 *
 * Vores hoved var gated på `!turenKoerer`, altså AFMONTERET når turen
 * sluttede — og gaten blev genåbnet ved hver ekstra runde
 * (`arbejdeEfterSvar`). Hver runde var en hel fold-cyklus, så det blinkede
 * proportionalt med antallet af runder, ikke med tiden.
 *
 * Fejlen var ikke gaten alene: ordet (`hovedTekst`) og gaten (`visTurhoved`)
 * blev udledt af HVER SIN definition af «kører». Derfor kunne hovedet sige
 * «Tænkte» mens turen stadig kørte. Tilstanden her er den ene sandhed begge
 * læser fra.
 */
export type HovedTilstand = 'aktiv' | 'formidlet' | 'afbrudt' | 'fejlet'

/**
 * Én sammenhængende del af turen — en besvarelse eller en runde.
 *
 * MÅLT 26/11-2026: `workBlocks` + `finalBlocks` er to BUNKER, ikke en
 * rækkefølge. Rækkefølgen «Besvarelse A → Runde 1 → Besvarelse B» kan derfor
 * ikke udtrykkes: A og B lægges i samme bunke, runden i den anden, og
 * visningen må rekonstruere ordenen af metadata. Det er ikke et
 * visningsproblem — dataene er kollapset.
 *
 * `segmenter` bevarer rækkefølgen. Hver sammenhængende blok af samme rolle er
 * ét segment, og `id` udledes af segmentets FØRSTE bloks indeks. Så længe
 * blokke kun appendes (SSE'en adresserer eksplicitte indeks, og et replay
 * sætter de samme indeks på ny) er id'et stabilt gennem hele turen — det er
 * forudsætningen for at hovedet kan folde ud uden at rykke rundens forælder.
 *
 * De to bunker er AFledt af denne liste, ikke omvendt, så eksisterende
 * forbrugere og tests beholder deres kontrakt.
 */
/**
 * Hvor segmentet ligger i turen — en SEPARAT egenskab fra dets rolle.
 *
 * `slags` siger hvad segmentet ER (arbejde eller besvarelse). `plassering`
 * siger hvor det ligger henne, og dermed hvor længe det skal blive stående.
 * De to må ikke blandes sammen: en runde efter slutsvaret er stadig arbejde,
 * men dens container skal leve til turen slutter — ikke forsvinde i det
 * øjeblik besvarelsen begynder.
 */
export type SegmentPlassering = 'foer' | 'foerste' | 'efter'

export type FlowSegment =
  | { slags: 'besvarelse'; id: string; gruppeId: string; nøgle: string; plassering: SegmentPlassering; blokke: ContentBlock[] }
  | { slags: 'runde'; id: string; gruppeId: string; nøgle: string; plassering: SegmentPlassering; blokke: ContentBlock[] }

export type SegmentRolle = FlowSegment['slags']

export interface ChatFlowModel {
  allSynthesis: string[]
  visibleSynthesis: string[]
  calmStatus: string
  /** Turens rækkefølge som besvarelse/runde-segmenter. Autoritativ. */
  segmenter: FlowSegment[]
  workBlocks: ContentBlock[]
  finalBlocks: ContentBlock[]
  hasObservableWork: boolean
  terminalState: ChatFlowTerminalState
  /** Turens hoved som ord — «Arbejder» mens den kører, «Arbejdet» når den er
   *  færdig, og «Tænker»/«Tænkte» på en tur uden værktøjskald (17/10-2026). */
  hovedTekst: string
  /** Hvilken af de fire hoved-tilstande turen er i. Se `HovedTilstand`. */
  hovedTilstand: HovedTilstand
  /** Hvilken af de fire arbejds-tilstande turen er i. Se `ArbejdsTilstand`. */
  arbejdsTilstand: ArbejdsTilstand
}

export interface AdaptiveSnapshot {
  shortDirectRuns: number
  multiStepRuns: number
  workExpansions: number
  livingOverrides: number
  calmOverrides: number
}

// `progress` er en projektion af værktøjskaldet, og ved persistens bliver de
// blokke samlet sidst i content_json — også efter det egentlige slutsvar. De
// er arbejde i folden, men kan derfor ikke bruges som svargrænse. De øvrige
// typer følger turens kronologiske rækkefølge og markerer sidste arbejdsrunde.
const ANSWER_BOUNDARY_TYPES = new Set<ContentBlock['type']>([
  'thinking', 'skill_surface', 'tool_use_summary', 'tool_use',
  // 18/11-2026: et medie-kald er ikke længere en `tool_use` (det blev sin
  // egen part, se `image_generation_call`), men det er stadig et STYKKE
  // ARBEJDE der skiller commentary fra slutsvaret. Uden den her ville tekst
  // skrevet efter et billedkald blive læst som slutsvar — og så forsvandt
  // Jarvis' mellemregning ned i svaret.
  'image_generation_call',
])

function normalizeLine(value: string | null | undefined): string {
  return (value ?? '').replace(/\s+/g, ' ').trim()
}

/** Mechanical tool output belongs in the disclosure, never in Chat's status rail. */
export function isMeaningfulStatus(value: string): boolean {
  if (!value) return false
  if (/^(?:kalder|kører kommando|koerer kommando|bash\b|edit_file\b)/i.test(value)) return false
  // working_step kommer før den asynkrone menneskelige rundeetiket. Interne
  // navne som `operator_bash` og `search_memory` må ikke blinke frem i det
  // tidsvindue; behold den seneste gode etiket eller brug UI'ens fallback.
  if (/\b(?:operator|mcp|tool)_[a-z0-9_]+\b/i.test(value)) return false
  if (/^[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?:\s*[:(].*)?$/i.test(value)) return false
  return true
}

function terminal(status: StreamStatus): Pick<ChatFlowModel, 'terminalState'> {
  if (status === 'done') return { terminalState: 'completed' }
  if (status === 'interrupted') return { terminalState: 'interrupted' }
  if (status === 'error') return { terminalState: 'failed' }
  return { terminalState: 'active' }
}

/**
 * Turens hoved som ord — hvad den laver NU, eller hvad den gjorde.
 *
 * Bjørn 17/10-2026: «istedet for arbejdsorløb så bare arbejder under kørslen og
 * arbejdet når den er færdig. og hvis det er tekst uden tool kald så tænker
 * under kørsel og tænkte efter.» Ordet bøjes altså i tid frem for at beskrive
 * et forløb, og det skelner en tur der rørte værktøjer fra en der kun tænkte.
 * Før stod der «Arbejdsforløb» i alle faser, hvilket hverken sagde hvad der
 * foregik eller om den var ovre.
 */
/**
 * De fire tilstande, udledt af ÉN «kører»-definition.
 *
 * Rækkefølgen er det, der gør dem ærlige:
 *
 * - `fejlet`/`afbrudt` vinder over alt andet — et terminalt udfald er turens
 *   sandhed, uanset hvad der ellers er i gang.
 * - `aktiv` kræver at ARBEJDET foregår: turen kører OG slutsvaret er ikke
 *   begyndt. Skriver jeg svaret, er arbejdet formidlet — også mens turen
 *   stadig løber. Den skelnen fandtes før som `!finalAnswerStarted` i
 *   `hovedTekst`; nu er den en del af tilstanden i stedet for en løs boolean.
 * - `arbejdeEfterSvar` slår `finalAnswerStarted`: et nyt run kan arbejde efter
 *   den låste besked, og så er turen aktiv igen selv om svaret står der.
 */
function hovedTilstandFor(
  state: ChatFlowTerminalState,
  koerer: boolean,
  finalAnswerStarted: boolean,
  arbejdeEfterSvar: boolean,
): HovedTilstand {
  if (state === 'failed') return 'fejlet'
  if (state === 'interrupted') return 'afbrudt'
  if (arbejdeEfterSvar) return 'aktiv'
  if (koerer && !finalAnswerStarted) return 'aktiv'
  return 'formidlet'
}

function hovedTekst(tilstand: HovedTilstand, harArbejde: boolean): string {
  switch (tilstand) {
    case 'aktiv':
      return harArbejde ? 'Arbejder' : 'Tænker'
    case 'afbrudt':
      return harArbejde ? 'Arbejdet afbrudt' : 'Afbrudt'
    case 'fejlet':
      return harArbejde ? 'Arbejdet fejlede' : 'Fejlede'
    case 'formidlet':
      return harArbejde ? 'Arbejdet' : 'Tænkte'
  }
}

/**
 * Blokkens SEMANTISKE rolle — ikke dens placering.
 *
 * Serverens `phase` er autoritativ når den findes (målt 26/11-2026:
 * `sse_v2_events.py` sætter den, `sseProtocol.ts` bærer den). Placeringen er
 * kun fallback for persisterede blokke uden fase — og den fallback er den
 * dokumenterede åbne begrænsning: en umærket tekstblok kan stadig skifte
 * rolle når `final_answer_start` ankommer. Blokke MED fase kan ikke.
 */
function rolleFor(
  block: ContentBlock,
  index: number,
  lastWorkIndex: number,
  finalAnswerStarted: boolean,
  terminalFallback: boolean,
): SegmentRolle {
  if (isDelivery(block)) return 'besvarelse'
  if (block.type !== 'text') return 'runde'
  if (block.phase === 'final_answer') return 'besvarelse'
  if (block.phase === 'commentary') return 'runde'
  // Fallback for persisterede blokke uden fase: efter det seneste kald, når
  // slutsvaret er begyndt (eller turen er terminal), er teksten besvarelsen.
  const efterKald = lastWorkIndex < 0
    || (index > lastWorkIndex && (finalAnswerStarted || terminalFallback))
  return efterKald ? 'besvarelse' : 'runde'
}

/**
 * Blokkens KILDEIDENTITET — uafhængig af hvor den står i den liste vi fik.
 *
 * ## Hvorfor ikke indekset (GPT, 26/11-2026)
 *
 * `liveChatBlokke()` kan gøre to ting med listen før den når os:
 * `udenHuller()` filtrerer `undefined`-huller væk (et run midt i en tur kan
 * efterlade dem), og `skillFlade` bliver PRÆPENDET foran de eksisterende
 * blokke. Begge forskubber indekset for alt bagefter. Et segment-id bygget på
 * indeks ville derfor skifte ved en reconnect der udfylder et hul — og
 * React ville rive containeren ned og bygge den op igen midt i turen.
 *
 * Kilden er derfor blokkens EGNE felter, i den rækkefølge de findes:
 *
 * - `tool_use.id` og `tool_result.tool_use_id` — serverens egne id'er.
 * - `attachment_id` / `tool_use_id` på medie-blokke.
 * - For `text` og `thinking`: `blokId`, som reduceren stempler ved blokkens
 *   fødsel. Den er den eneste kilde der er uforanderlig gennem hele turen —
 *   teksten vokser under pacing, `phase` kan sættes senere, og positionen
 *   forskubber sig. Persisterede `text`-blokke bærer serverens `blok_id` som
 *   `blokId` (hydreret i `foldToolResults`); ældre persisterede blokke og
 *   `thinking` har intet, og deres liste er frossen, så forekomsten pr. type
 *   er stabil.
 *
 * Nøglen er ikke garanteret unik på tværs af ture — det behøver den ikke.
 * Den bruges som React-key inden for én turs segmentliste.
 */
function kildeNoegle(block: ContentBlock, forekomst: number): string {
  // 1. Den UFORANDERLIGE identitet fra kilden vinder altid (26/11-2026).
  //
  //    Før blev nøglen bygget på `hash(block.text)`. Men `model.segmenter`
  //    bygges fra `pacedBlocks`, hvor teksten VOKSER for hvert frame — så
  //    React-key'en skiftede under selve pacingen, containeren blev remounted,
  //    faden startede forfra, og noden var aldrig den samme to frames i træk.
  //    Målingen af `tool_use:k1` viste kun at ET KALD stod stille; den sagde
  //    intet om den tekst der voksede. `blokId` stemples ved fødslen og rører
  //    sig aldrig.
  if ('blokId' in block && block.blokId) return block.blokId
  // 2. Naturlig identitet fra protokollen, hvor den findes.
  switch (block.type) {
    case 'tool_use':
      return `tool_use:${block.id}`
    case 'image':
    case 'file':
    case 'video':
      return `${block.type}:${block.attachment_id || block.tool_use_id || block.filename || block.url || ''}:${forekomst}`
    // 3. Persisterede blokke uden `blokId`. Deres liste er FROSSEN — den
    //    bygges én gang fra `content_json` og muteres aldrig — så forekomsten
    //    pr. type er stabil. Tekst og fase indgår bevidst IKKE: teksten er
    //    mutable, og `phase` kan sættes senere; en nøgle der læser dem kan
    //    skifte under brugerens øjne.
    case 'text':
    case 'thinking':
      return `${block.type}:${forekomst}`
    default:
      return `${block.type}:${forekomst}`
  }
}

/**
 * Ankeret i et segments PRÆSENTATIONSIDENTITET (`nøgle`).
 *
 * Som `kildeNoegle` (`blokId` først, så protokollens egne id'er), men to
 * bloktyper uden `blokId` bruger her deres eget id i stedet for forekomsten.
 * `kildeNoegle` er urørt, så provenance (`id`) er uændret.
 *
 * FALLBACK for blokke uden `blokId` og uden eget id (persisteret tekst og
 * tænkning m.fl.): `<type>:<forekomst>`, talt inden for blokkens `roundKey`.
 * Den er kun stabil fordi den persisterede liste er frossen: indsættes der en
 * ny blok UDEN `blokId` af samme type tidligere i samme gruppe, rykker den.
 */
function ankerNoegle(block: ContentBlock, forekomst: number): string {
  if (block.type === 'image_generation_call') return `image_generation_call:${block.id}`
  if (block.type === 'approval') return `approval:${block.approval_id}`
  return kildeNoegle(block, forekomst)
}

/**
 * Giver hvert segment dets `nøgle`: `gruppeId` + FØRSTE bloks anker.
 *
 * Ikke et løbenummer: et helt segment indsat tidligere i samme runde må ikke
 * flytte de efterfølgende segmenters identitet. Kører efter grupperingen,
 * fordi en ledende `skill_surface` kan overdrage `id`/`gruppeId` undervejs —
 * den er derfor heller ikke anker, når segmentet har andet indhold.
 *
 * Grænse: smelter en sen blok ind FORAN segmentets første blok, er det en ny
 * første blok og dermed en ny nøgle. Append rører den aldrig.
 */
function saetNoegler(segmenter: FlowSegment[]): void {
  const sette = new Map<string, number>()
  for (const segment of segmenter) {
    let anker: string | undefined
    let skillAnker: string | undefined
    for (const block of segment.blokke) {
      const rk = gruppeNoegle(block) ?? ''
      const basis = `${rk}|${ankerNoegle(block, 0).replace(/:\d+$/, '')}`
      const forekomst = sette.get(basis) ?? 0
      sette.set(basis, forekomst + 1)
      if (block.type === 'skill_surface') skillAnker ??= ankerNoegle(block, forekomst)
      else anker ??= ankerNoegle(block, forekomst)
    }
    const eget = anker ?? skillAnker ?? segment.id
    // Uden `roundKey` er `gruppeId` blot `id` — så bærer ankeret alene.
    segment.nøgle = segment.gruppeId === segment.id ? eget : `${segment.gruppeId}|${eget}`
  }
}

/**
 * Gruppens AUTORITATIVE identitet — serverens `roundKey` når den findes.
 *
 * ## Hvorfor (9/12-2026, Bjørn)
 *
 * `roundKey` er runtime'ens egen rundeidentitet (`<run>:round:<n>`), stempel
 * på blokken ved dens fødsel og bevaret gennem persistens. Code mode har
 * brugt den længe (`raekkeModel.ts`), men chat-modellen udledte sin gruppe af
 * en heuristik om roller og `delivery`. Det giver to veje til «hvad hører
 * sammen», og de kan være uenige.
 *
 * Reglen er derfor: en `runde`-blok med `roundKey` hører til PRÆCIS den
 * gruppe, uanset hvad der ellers står omkring den. Et nyt `roundKey` starter
 * en ny gruppe — den er den kanoniske grænse, ikke en gættet rækkefølge.
 *
 * Uden `roundKey` (ældre server, persisteret besked fra før feltet) falder
 * gruppen tilbage til segmentets egen kildeidentitet. Så er adfærden præcis
 * som før, og der opfindes ingen identitet der ikke findes i data.
 */
function gruppeNoegle(block: ContentBlock): string | undefined {
  const rk = (block as { roundKey?: string }).roundKey
  return rk || undefined
}

/**
 * Grupperer blokkene i sammenhængende segmenter, så rækkefølgen bevares.
 *
 * `nøgle` er præsentationens livscyklus-identitet (se `saetNoegler`).
 *
 * `id` kommer fra segmentets FØRSTE bloks KILDEIDENTITET (se `kildeNoegle`),
 * ikke fra dets position. Det er hele forskellen: en reconnect der udfylder et
 * hul, eller en `skillFlade` der præpendes, forskubber positionen men rører
 * ikke kilden — og så beholder containeren sin React-instans.
 *
 * `gruppeId` er den SEMANTISKE gruppe: serverens `roundKey` når den findes,
 * ellers `id`. To segmenter med samme `gruppeId` er samme runde, og et
 * `roundKey`-skift er den eneste måde en ny runde opstår. Det gør «præcis én
 * destination for hvert kanonisk element» strukturelt sandt i stedet for en
 * kontrol nogen skal huske at kalde.
 *
 * `plassering` er en SEPARAT egenskab fra `slags`. En runde er arbejde
 * (`slags: 'runde'`) uanset hvor den står, men dens container skal blive
 * synlig indtil turafslutningen — også når den ligger efter slutsvaret. Det er
 * `plassering` der bærer den levetid, ikke rollen.
 */
function byggSegmenter(
  blokke: readonly ContentBlock[],
  lastWorkIndex: number,
  finalAnswerStarted: boolean,
  terminalFallback: boolean,
  finished = false,
): FlowSegment[] {
  const ud: FlowSegment[] = []
  const sette = new Map<string, number>()
  let foersteBesvarelse = -1
  const explicitProtocol = hasRuntimeAnswerContract(blokke)
  let answerIndex = answerBoundaryIndex(blokke)
  if (finished && answerIndex < 0) answerIndex = finishedAnswerIndex(blokke)
  for (let index = 0; index < blokke.length; index += 1) {
    const block = blokke[index]
    if (!block) continue
    const rolle = block.type === 'text' && (explicitProtocol || answerIndex >= 0)
      ? (answerIndex >= 0 && index >= answerIndex ? 'besvarelse' : 'runde')
      : rolleFor(block, index, lastWorkIndex, finalAnswerStarted, terminalFallback)
    const basis = kildeNoegle(block, 0).replace(/:\d+$/, '')
    const forekomst = sette.get(basis) ?? 0
    sette.set(basis, forekomst + 1)
    const id = kildeNoegle(block, forekomst)
    const rk = gruppeNoegle(block)
    const sidste = ud[ud.length - 1]
    const forrigeBlok = sidste?.blokke[sidste.blokke.length - 1]
    const sammeLoefte = forrigeBlok?.type !== 'text' || block.type !== 'text'
      || forrigeBlok.delivery === block.delivery
    // Gruppegrænsen: en RUNDE med `roundKey` hører kun sammen med et segment
    // der bærer præcis samme nøgle. Besvarelser påvirkes ikke — svaret er
    // ikke en runde, og dets blokke bærer ingen `roundKey`.
    const sammeGruppe = rolle !== 'runde' || !rk || sidste?.gruppeId === rk
    if (sidste && sidste.slags === rolle && sammeLoefte && sammeGruppe) {
      // Et segment der allerede har en id beholder den. `skillFlade` bliver
      // præpendet af `liveChatBlokke` og smelter sammen med det første
      // runde-segment — men den må ikke ARVE segmentets identitet, for så
      // skifter id'et i det øjeblik skillefladen forsvinder igen.
      if (sidste.id.startsWith('skill_surface:')) {
        sidste.id = id
        if (!sidste.gruppeId.startsWith('round:')) sidste.gruppeId = id
      }
      sidste.blokke.push(block)
      continue
    }
    // `foersteBesvarelse` sættes EFTER segmentet er lagt, så det første
    // besvarelses-segment selv får `'foerste'` — ikke `'efter'`.
    const plassering: SegmentPlassering = rolle === 'besvarelse'
      ? (foersteBesvarelse < 0 ? 'foerste' : 'efter')
      : (foersteBesvarelse < 0 ? 'foer' : 'efter')
    ud.push({ slags: rolle, id, gruppeId: rk ?? id, nøgle: '', plassering, blokke: [block] })
    if (rolle === 'besvarelse' && foersteBesvarelse < 0) foersteBesvarelse = ud.length - 1
  }
  saetNoegler(ud)
  return ud
}

function isDelivery(block: ContentBlock): boolean {
  return block.type === 'image' || block.type === 'video' || block.type === 'file'
}

/**
 * En genereret `text/html` er en widget. Definitionen bor nu kun i
 * `BlocksRenderer`; her lå den også for at kunne flytte flader i bunden —
 * og den regel er væk (se kommentaren nedenfor).
 */

/**
 * Placeringen er forfatterens valg (9/12-2026, Bjørn).
 *
 * Her lå `leveranceIBunden`, der flyttede hver widget ned under prosaen. Den
 * løste et ægte problem — `vis_widget` kaldes typisk i en runde FØR teksten
 * skrives, så widgettens naturlige indeks var øverst, og den hoppede ned da
 * den persisterede besked afløste den levende.
 *
 * Men reglen gjorde kompositionen umulig: tre flader genereret under arbejdet
 * endte altid i samme bunke. Bjørn ophævede den: «Der er forskel på, hvornår
 * en præsentation bliver genereret, og hvor du vælger at placere den i
 * slutsvaret.» Serveren monterer nu fladen dér hvor markøren `⟦flade:<id>⟧`
 * står i teksten (`_monter_paa_plads` i `visible_runs_outcomes`), så
 * rækkefølgen kommer fra data og ikke fra en klient-regel.
 */

function synthesisLines(input: ChatFlowInput): string[] {
  const candidates: string[] = []
  for (const block of input.blocks) {
    // `blocks` kan være sparsomt: SSE'en adresserer blokke med et eksplicit
    // indeks, og falder et indeks ud (gen-tilslutning midt i et run), står der
    // et hul — og `for…of` gør et hul til `undefined`. De øvrige læsninger i
    // denne fil værner allerede (`if (block && …)`, `if (!block) continue`);
    // denne manglede, og krasjede i produktion 15/10-2026 med
    // «can't access property "type", s is undefined».
    if (block && block.type === 'tool_use_summary') candidates.push(block.summary)
  }
  candidates.push(...Object.values(input.rundeEtiketter ?? {}))
  candidates.push(...Object.values(input.tankeResumeer ?? {}))
  const step = normalizeLine(input.workingStep)
  if (isMeaningfulStatus(step)) candidates.push(step)

  const seen = new Set<string>()
  const result: string[] = []
  for (const candidate of candidates) {
    const normalized = normalizeLine(candidate)
    if (!normalized || seen.has(normalized)) continue
    seen.add(normalized)
    result.push(normalized)
  }
  return result
}

/**
 * De fire tilstande, udledt af fire fakta: kører turen, har den arbejde at
 * vise, er svaret begyndt, og står der allerede noget på skærmen.
 *
 * Rækkefølgen er en prioritering, ikke vilkårlig:
 *
 * 1. `summary` når turen er TERMINAL. Så er forløbet et faktum, og hovedet
 *    bærer ordet i datid («Arbejdet»/«Tænkte»).
 * 2. `history` når svaret er begyndt men turen stadig løber. Arbejdet er
 *    overstået, men turen er ikke — det er dét vindue hvor en to-tilstands
 *    visning enten viste for meget eller for lidt.
 * 3. `active` når der er arbejde at vise. Den kørende tilstand.
 * 4. `history` også når et direkte svar allerede skrives: der ER indhold på
 *    skærmen, så der er intet at fylde ud. (Uden denne gren ville et direkte
 *    svar vise en «Tænker»-linje oven over sin egen tekst.)
 * 5. `placeholder` ellers: turen er startet, der er intet at vise endnu.
 *    Det er den tilstand der tidligere slet ikke fandtes, og som gjorde
 *    skærmen tom i det vindue hvor turen lige var begyndt.
 */
function arbejdsTilstandFor(
  end: ChatFlowTerminalState,
  harArbejde: boolean,
  finalAnswerStarted: boolean,
  harSvar: boolean,
): ArbejdsTilstand {
  if (end !== 'active') return 'summary'
  if (finalAnswerStarted) return 'history'
  if (harArbejde) return 'active'
  if (harSvar) return 'history'
  return 'placeholder'
}

/** Derives Chat presentation without changing or generating the underlying run data. */
export function deriveChatFlow(input: ChatFlowInput): ChatFlowModel {
  const allSynthesis = synthesisLines(input)
  const visibleSynthesis = allSynthesis.slice(-3)
  const end = terminal(input.status)
  // Den ENE «kører»-definition. `arbejdeEfterSvar` dækker vinduet mellem to
  // streams, hvor `status` allerede er `done` men et nyt run er i gang.
  const koerer = input.status === 'working' || !!input.arbejdeEfterSvar
  const terminalFallback = end.terminalState !== 'active' && !input.finalAnswerStarted

  let lastWorkIndex = -1
  for (let index = 0; index < input.blocks.length; index += 1) {
    const block = input.blocks[index]
    if (block && ANSWER_BOUNDARY_TYPES.has(block.type)) lastWorkIndex = index
  }

  const segmenter = byggSegmenter(input.blocks, lastWorkIndex, input.finalAnswerStarted, terminalFallback, end.terminalState === 'completed' && !koerer)
  // De to bunker er AFledt af segmenterne — samme indhold og samme rækkefølge
  // som før, så hver eksisterende læser (pacing, `harSlutblok`,
  // `transcriptFilter`) er uændret. Forskellen er at rækkefølgen nu FINDES
  // som data, i stedet for at skulle rekonstrueres af visningen.
  const workBlocks: ContentBlock[] = segmenter
    .filter((segment) => segment.slags === 'runde')
    .flatMap((segment) => segment.blokke)
  const finalBlocks: ContentBlock[] = segmenter
    .filter((segment) => segment.slags === 'besvarelse')
    .flatMap((segment) => segment.blokke)

  // `thinking` tæller ikke som observerbart arbejde (målt 14/11-2026): uden
  // denne udelukkelse sagde hovedet «Arbejder» på en tur der kun tænkte — og
  // «Arbejdet afbrudt» på en tur der blev afbrudt før noget arbejde. Bjørns
  // regel fra 17/10-2026 er den modsatte: «hvis det er tekst uden tool kald så
  // tænker under kørsel og tænkte efter».
  const hasObservableWork = workBlocks.some((block) => (
    (block.type !== 'text' && block.type !== 'thinking')
    || (block.type === 'text' && block.phase === 'commentary')
  )) || allSynthesis.length > 0
  return {
    allSynthesis,
    visibleSynthesis,
    calmStatus: visibleSynthesis.at(-1) ?? 'Jarvis tænker ...',
    // Runde-metadataen skal blive sammen med arbejdet. `BlocksRenderer`
    // fjerner selve metadata-blokken fra output og bruger dens ids til at
    // placere etiketten og tænke-resuméet ved den rigtige værktøjsrunde.
    segmenter,
    workBlocks,
    // Rækkefølgen er serverens: fladerne er allerede monteret på deres
    // markørplads i `_monter_paa_plads`, så klienten må ikke omordne dem.
    finalBlocks,
    hasObservableWork,
    ...end,
    // «Kører» er arbejdsfasen. Det er den ENE definition: hovedets tilstand,
    // hovedets ord og visningens gate læser alle denne. Før blev ordet udledt
    // af `status === 'working' && !finalAnswerStarted`, mens gaten brugte
    // `streaming || arbejdeEfterSvar` — to svar på samme spørgsmål, og derfor
    // kunne hovedet sige «Tænkte» mens turen kørte (målt 18/11-2026).
    hovedTilstand: hovedTilstandFor(
      end.terminalState,
      koerer,
      input.finalAnswerStarted,
      !!input.arbejdeEfterSvar,
    ),
    hovedTekst: hovedTekst(
      hovedTilstandFor(
        end.terminalState,
        koerer,
        input.finalAnswerStarted,
        !!input.arbejdeEfterSvar,
      ),
      hasObservableWork,
    ),
    arbejdsTilstand: arbejdsTilstandFor(
      end.terminalState,
      hasObservableWork,
      input.finalAnswerStarted,
      finalBlocks.some((block) => block.type !== 'text' || block.text.trim().length > 0),
    ),
  }
}

/** Deterministic and intentionally conservative; callers cache this once per run. */
export function chooseAdaptiveMode(snapshot: AdaptiveSnapshot): 'living' | 'calm' {
  if (snapshot.workExpansions + snapshot.livingOverrides >= snapshot.calmOverrides + 2) {
    return 'living'
  }
  if (
    snapshot.shortDirectRuns >= 4
    && snapshot.shortDirectRuns >= snapshot.multiStepRuns * 2
    && snapshot.calmOverrides >= snapshot.livingOverrides
  ) {
    return 'calm'
  }
  return 'living'
}
