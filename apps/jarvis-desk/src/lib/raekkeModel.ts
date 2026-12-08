/**
 * Rækkevisningen: fra flad blok-liste til «arbejde + svar».
 *
 * ## Hvorfor den er et eget modul
 *
 * Delingen er hele forskellen mellem det der virker og det der ikke gør, og
 * den har intet med React at gøre. Den ligger her, så den kan måles uden at
 * rendere noget — se `raekkeModel.test.ts`.
 *
 * ## Reglen (Bjørn 22/9-2026)
 *
 * «hans små korte synteser mellem tool kald … det du lige har lavet er flere
 * beskeder med endelig svar.»
 *
 * En assistent-besked er én flad liste. Rækkevisningen skal dele den i to:
 *
 * - **arbejdet** — værktøjskald, tanker, og de korte tekststykker Jarvis
 *   skriver MELLEM kaldene. Det folder sig sammen bag én linje.
 * - **svaret** — de tekst-blokke der ligger efter det SIDSTE værktøjskald.
 *   Det står frit og forsvinder aldrig.
 *
 * Skillelinjen gælder KUN tekst. En tanke er arbejde uanset hvor den står:
 * lagde vi en afsluttende tanke i svaret, ville rå tankestrøm blive tegnet
 * som replik.
 *
 * Skillelinjen er altså det sidste `tool_use`. Alt tekst før det er
 * narration undervejs; alt tekst efter er svaret. Ingen anden markør er
 * nødvendig, og vi opfinder ikke en: serveren sender ikke nogen.
 *
 * ## Kanten der er nem at ramme forkert
 *
 * En besked UDEN værktøjskald er rent svar. Havde vi sagt «sidste tekstblok
 * er svaret», ville en besked med to afsnit have lagt det første afsnit ind
 * i et tomt arbejdsområde — og så stod der «Thought for 0s · 0 tool calls»
 * over en almindelig replik. Derfor er reglen bundet til `tool_use`, ikke
 * til tekstens plads.
 */
import type { ContentBlock } from './sseProtocol'

/** Et element i arbejdsområdet: enten en række eller et kort mellemsvar. */
export type ArbejdsElement =
  | { slags: 'blok'; blok: ContentBlock; noegle?: string }
  | { slags: 'mellemsvar'; tekst: string; noegle?: string }
  /**
   * Et SPOR af progress-blokke, ikke én række pr. blok. Bjørn 23/9-2026:
   * «burde det ikk bare være en linje der opdater status? og så kan man
   * udvide den som de andre?» — ni «Kører kommando: python» under hinanden
   * er støj, ikke information. Bobblevisningen grupperer dem allerede
   * (`progress_trail`, BlocksRenderer.ts:61); det her er det samme greb.
   */
  | { slags: 'spor'; trin: ProgressBlok[] }

type ProgressBlok = Extract<ContentBlock, { type: 'progress' }>

export interface RaekkeOpdeling {
  /** Alt der folder sig sammen bag turens hoved, i rækkefølge. */
  arbejde: ArbejdsElement[]
  /** Det der bliver stående: svaret. Tom liste = intet svar endnu. */
  svar: ContentBlock[]
  /**
   * Svaret i RÆKKEFØLGE, delt så runder efter foldet kan tegnes som runder.
   *
   * `svar` alene er flad: den kan ikke fortælle om en blok var en ny runde
   * værktøjskald eller et stykke tekst. Uden den forskel faldt runderne efter
   * foldet i bobble-sproget (se `SvarSektion`). Læses af `RaekkeTranskript`;
   * `svar` bliver stående uændret til gate-beregningen (`svarBegyndt`).
   */
  svarSektioner: SvarSektion[]
  /** Til turens hoved: «Thought for {sekunder}s · {kald} tool calls». */
  kald: number
  sekunder: number
}

export type ArbejdsSektion =
  | { slags: 'syntese'; tekst: string; noegle?: string }
  | { slags: 'enkelt'; element: ArbejdsElement }
  | { slags: 'runde'; elementer: ArbejdsElement[] }

/**
 * En sektion af SVARET — efter foldet.
 *
 * Efter den første `final_answer`-blok kan der komme nye værktøjskald (fx en
 * hukommelses-skrivning, et `suggest_next_task`). De er arbejde, men de hører
 * til EFTER svaret: de skal stå synligt og kan ikke gemmes i den fold der
 * allerede er lukket.
 *
 * Bjørn 27/11-2026: «runderne uden for hoved bruger ikk samme visning som dem
 * inden i hoved... de rigtige er dem inde i foldet». Målt på hans to
 * skærmbilleder: uden for foldet faldt de i `svar`, som tegnes af
 * `BlocksRenderer` — bobble-sproget med `ToolGroupCard`s faste `</>`-ikon, ur,
 * og tænkningen som sin EGEN linje. Inde i folden tegnes de af `Arbejdsrunde`:
 * ét ikon kun på den aktive runde, tænkningen samlet ind bag chevronen, én
 * linje pr. runde. To sprog for den samme ting, valgt af ét boolean-flag.
 *
 * Sektionen her bærer rækkefølgen: teksten og runderne stod blandet i `svar`,
 * og en flad opdeling ville flytte dem. `blokke` er alt der ikke er arbejde
 * (tekst, leverancer), `runde` er en sammenhængende runde værktøjskald.
 */
export type SvarSektion =
  /** `noegle` tæller KUN svar-sektioner. En sen runde der indskydes mellem
   *  dem flytter derfor ikke svarets nøgle — ellers remountes paragraffen. */
  | { slags: 'blokke'; blokke: ContentBlock[]; noegle: string }
  | { slags: 'runde'; elementer: ArbejdsElement[] }

/** Behold hver syntese synlig, og saml de følgende detaljer i én foldbar række. */
export function opdelArbejdsrunder(arbejde: readonly ArbejdsElement[], codeLifecycle = false, faerdig = false): ArbejdsSektion[] {
  if (codeLifecycle && harAutoritativeRunder(arbejde)) return opdelEfterRundeidentitet(arbejde, faerdig)
  const sektioner: ArbejdsSektion[] = []
  let elementer: ArbejdsElement[] = []
  const afslut = () => {
    if (elementer.some((e) => e.slags === 'blok' && (e.blok.type === 'tool_use'
      || (codeLifecycle && e.blok.type === 'thinking')))) {
      sektioner.push({ slags: 'runde', elementer })
    } else {
      for (const element of elementer) sektioner.push({ slags: 'enkelt', element })
    }
    elementer = []
  }
  for (const e of arbejde) {
    if (e.slags === 'mellemsvar') {
      afslut()
      sektioner.push({ slags: 'syntese', tekst: e.tekst, ...(codeLifecycle ? { noegle: e.noegle } : {}) })
    } else {
      if (codeLifecycle && starterNyRunde(elementer, e)) {
        // Tænkeblokke der kom EFTER forrige rundes sidste kald hører til DEN
        // runde der nu begynder: de er forberedelse til det arbejde der følger.
        // De flytter derfor med over i stedet for at blive en hale på den
        // forrige — indholdet og ejerskabet bevares, kun rundens grænse flyttes.
        const baerende: ArbejdsElement[] = []
        while (elementer.length) {
          const hale = elementer[elementer.length - 1]
          if (hale?.slags === 'blok' && hale.blok.type === 'thinking') baerende.unshift(elementer.pop()!)
          else break
        }
        afslut()
        elementer.push(...baerende)
      }
      elementer.push(e)
    }
  }
  afslut()
  return sektioner
}

/** Hvad der åbner en ny arbejdsrunde i Code Mode.
 *
 * KUN et værktøjskald med en ANDEN `roundId`. En tænkeblok er ikke en grænse
 * (rettet 30/11-2026).
 *
 * Her stod før `if (next.blok.type === 'thinking') return tools.every((t) =>
 * t.roundComplete)` — altså: enhver tanke efter en afsluttet runde blev sin
 * egen sektion. Målt i den kørende Desk: to værktøjskald gav TRE rundesektioner,
 * hvor de to var rene tænkeblokke, og hver ny sektion blev født med
 * `overdraget = false` — altså en ny AKTIV rundelinje midt i en tur der ikke
 * havde nogen ny runde. Det er den «genopståen» Bjørn så, og den gav samtidig
 * to linjer der begge fremstod aktive.
 *
 * En tanke efter `round_complete` er forberedelse til syntesen eller til det
 * næste arbejde. Den hører til den runde der følger — ikke til en ny rundes
 * visuelle identitet. Kommer der aldrig et nyt kald, bliver den stående i den
 * runde den kom efter, hvilket er præcis dens faktiske ejerskab.
 */
function starterNyRunde(elementer: readonly ArbejdsElement[], next: ArbejdsElement): boolean {
  if (next.slags !== 'blok') return false
  const tools = elementer.flatMap((e) => e.slags === 'blok' && e.blok.type === 'tool_use' ? [e.blok] : [])
  if (!tools.length) return false
  if (next.blok.type !== 'tool_use') return false
  const previous = tools[tools.length - 1]!
  return Boolean(previous.roundId && next.blok.roundId && previous.roundId !== next.blok.roundId)
}

/** Blokke der tegnes som en række i arbejdsområdet.
 *
 * `progress` er narrationen fra live-working_step, persisteret så forløbet
 * overlever en reload. Den er ARBEJDE uanset hvor den står — lå den i
 * svaret, ville «Analyserede billede…» blive tegnet som replik. */
function erArbejdsBlok(b: ContentBlock): boolean {
  return b.type === 'tool_use' || b.type === 'thinking'
    || b.type === 'skill_surface' || b.type === 'progress'
    // `approval` hører til ARBEJDET (2/11-2026). Uden den faldt en godkendelse
    // der stod efter sidste værktøjskald i `svar` — og blev tegnet som en del
    // af replikken, nederst i beskeden under slutteksten. Målt på Bjørns
    // skærmbillede af code mode: «Hvorfor vises de i bunden af din besked?»
    // `chatFlowModel` havde reglen; denne model havde den ikke, så fixet i
    // `fletGodkendelser` blev kun synligt i chat mode.
    || b.type === 'approval'
}

/** En LEVERANCE — noget Jarvis lægger frem TIL brugeren: et billede han har
 *  lavet, eller en fil han har udgivet. Den er ikke arbejde. Den skal SES, og
 *  den må derfor aldrig foldes væk bag turens hoved.
 *
 *  Målt 27/9-2026 i Bjørns tråd: et genereret billede lå MIDT i beskeden —
 *  efter sit eget værktøj, men FØR de senere kald (`analyze_image`,
 *  `remember_this`). Skillelinjen er det sidste `tool_use`, så billedet faldt
 *  i arbejdet og forsvandt bag den sammenfoldede runde. Det samme billede stod
 *  frit i mobilen, fordi mobilen bærer filen på beskeden frem for i en række.
 *  Reglen her er den samme: leverancen hører til svaret. */
function erLeverance(b: ContentBlock, venterPaaSlutsvar = false): boolean {
  if (b.type !== 'image' && b.type !== 'file' && b.type !== 'video') return false
  // Mens arbejdet koerer er en mediefil et ARBEJDSARTEFAKT, ikke en leverance.
  // Den bevares i arbejdsrunden — den monteres ikke som slutsvar. Gaten er
  // runtime's eget loefte (`final_answer_start` / `delivery: terminal`), ikke
  // et gaet om at turen er faerdig. Maalt 8/12-2026: uden den blev en flade
  // der ankom midt i en arbejdsrunde loeftet ud i svar-lanen med det samme,
  // mens desk og mobil ventede — de tre veje drev fra hinanden.
  return !venterPaaSlutsvar
}

/**
 * Del en assistent-besked op. Rækkefølgen bevares nøjagtigt — en syntese
 * skal stå mellem de to kald den faktisk stod imellem.
 */
const erLeveranceTekst = (b: Extract<ContentBlock, { type: 'text' }>) =>
  b.delivery === 'terminal' || b.code_answer_start === true || b.phase === 'final_answer'

export function opdel(blokke: readonly ContentBlock[], underArbejde = false, svarLaast = false, codeLifecycle = false, faerdig = false): RaekkeOpdeling {
  // `svarLaast` er runtime's eget loefte om at slutsvaret er begyndt. Den blev
  // sendt ind foer men aldrig brugt; nu er den den praecise gate for om en
  // mediefil er leverance eller arbejde.
  const venterPaaSlutsvar = underArbejde && !svarLaast
  // Skillelinjen: indekset EFTER det sidste vaerktoejskald. Findes der ingen
  // kald, er hele beskeden svar, og arbejdsomraadet forbliver tomt.
  let sidsteKald = -1
  for (let i = 0; i < blokke.length; i++) {
    const b = blokke[i]
    if (b && b.type === 'tool_use') sidsteKald = i
  }

  // Er svaret BEGYNDT, kan et senere vaerktoejskald ikke goere det til arbejde.
  //
  // MÅLT 21/11-2026 (Bjørn: «du kalder en extra runde efter din slut besked og
  // det forvirre hovede.. og giver de tomme skærme efter foldet og dump»): en
  // tur der skriver sit svar og DEREFTER kalder et vaerktoej — fx en
  // hukommelses-skrivning — flyttede skillelinjen frem til det kald. Saa faldt
  // slutteksten ned i arbejdet, som ligger inde i folden: tom skaerm, og
  // teksten dumpet bagefter.
  //
  // Reglen: naar der ingen tekst er efter det sidste kald, hoerer den tekst der
  // staar FOER det til svaret — kaldet er en efterhaands-handling, ikke en ny
  // runde. Vi gaar tilbage kald for kald indtil graensen har tekst efter sig.
  //
  // ── LÅST (26/11-2026) ────────────────────────────────────────────────────
  //
  // MÅLT 26/11-2026 (Bjørn: «blinket sker fordi hoved først folder ved din
  // sidste syntese og så merger vi syntese og slut besked»): gennemløbet
  // ovenfor kørte FORFRA ved hver render. Det gjorde graensen til en funktion
  // af listens NUVÆRENDE længde, ikke af hvad brugeren allerede havde set:
  // landede der en syntese efter svaret, fandt det nye gennemløb tekst efter
  // det NYE sidste kald — og graensen rykkede FREM. Slutbeskeden blev dermed
  // arbejde, mens den stod på skærmen, og den sene syntese blev det eneste
  // svar. Det er den «teleportering» der har været repareret på visningen
  // mange gange uden at forsvinde: fejlen sad i klassificeringen.
  //
  // Graensen er derfor MONOTON: den maa gaa baglaens, aldrig frem. Vi finder
  // den baglaens-graense der giver det STØRSTE svar — altså den tidligste
  // grænse hvor der stadig er tekst efter sig — og bruger den. Så kan en
  // senere blok ikke skubbe noget ind i folden, uanset hvor mange runder der
  // kommer bagefter.
  // Den FØRSTE blok serveren selv har stemplet `final_answer` — hvor svaret
  // begyndte. -1 = serveren har ikke sagt det, og klienten gætter ikke.
  // The persisted code boundary survives legacy phase normalisation. Read
  // block metadata even when the historical row has no transient live lock.
  // ── DEN TERMINALE LEVERANCE EJER GRÆNSEN (28/11-2026) ────────────────────
  //
  // Runtime's `delivery === 'terminal'` er det eksplicitte løfte om hvilken
  // blok der ER slutsvaret — det signal der allerede åbner folden
  // (`terminalContentVisible`). Grænsen brugte det ikke: den faldt på den
  // FØRSTE `code_answer_start`, og så blev hver syntese før slutsvaret
  // klassificeret som svar og stod uden for folden for evigt.
  //
  // MÅLT 28/11-2026 på forløbet `r0 → Syntese-A → R1 → Syntese-B → R2 →
  // Syntese-C` (Bjørn: «foldet i code mode tager kun runder før foldet, det
  // skal også tage synteserne før foldet»): med grænsen på A gav `opdel`
  // `FOLD=[r0]`, `SVAR=[A,R1,B,R2,C]`. Med grænsen på den terminale C giver
  // den `FOLD=[r0,A,R1,B,R2]`, `SVAR=[C]` — synteserne hører til i folden,
  // og kun slutsvaret står uden for den.
  //
  // Grænsen er stadig MONOTON: den terminale blok kan ikke komme før de blokke
  // den følger, så en senere blok kan ikke skubbe noget ind i folden bagud.
  // Findes der ingen terminal-slot (ældre relay, chat mode), gælder den gamle
  // regel uændret.
  const terminalIndeks = blokke.findIndex((b) => b?.type === 'text' && b.delivery === 'terminal')
  let foersteSvar = terminalIndeks >= 0
    ? terminalIndeks
    : blokke.findIndex((b) => b?.type === 'text' && b.code_answer_start)
  const explicitProtocol = blokke.some((b) => b?.type === 'text' && b.code_answer_protocol === 1)
  if (foersteSvar < 0 && !explicitProtocol) {
    foersteSvar = blokke.findIndex((b) => b?.type === 'text' && b.phase === 'final_answer')
  }
  if (terminalIndeks < 0 && foersteSvar >= 0 && sidsteKald < 0) {
    // A plain multi-block reply has no work boundary to hide earlier prose.
    foersteSvar = blokke.findIndex((b) => b?.type === 'text')
  }
  if (foersteSvar >= 0) {
    sidsteKald = -1
    for (let i = 0; i < foersteSvar; i++) {
      if (blokke[i]?.type === 'tool_use') sidsteKald = i
    }
  }

  const arbejde: ArbejdsElement[] = []
  const svar: ContentBlock[] = []
  let kald = 0
  let sekunder = 0

  // ── Runden EFTER foldet hører til efter foldet (Bjørn 26/11-2026) ────────
  //
  // MÅLT 26/11-2026 i en headless browser: efter foldet var gruppe-højden 0
  // både FØR og EFTER det sene kald — 3902 af 3,6 mio. pixels ændrede sig,
  // udelukkende i hovedets label. Kaldet lå i `arbejde`, som er den gruppe
  // der foldes, så runden var usynlig indtil man åbnede hovedet.
  //
  // Bjørn: «runderne skal blive stående synlige efter foldet — og først fade
  // ud når serveren melder done. Ikke gemmes væk, ikke flyttes.»
  //
  // `arbejdeEfterSvar` i reduceren råber allerede «her er arbejde efter
  // svaret», men den styrer kun om folden skal ÅBNE. Klassificeringen her
  // svarede «det er arbejde» — og så lukkede folden det inde igen.
  //
  // Reglen: alt efter den første `final_answer`-blok er EFTER folden. Et
  // værktøjskald der er arbejde, men står efter svaret, er en ny runde
  // brugeren skal kunne se — ikke arbejde der skal skjules. Kun når svaret
  // ikke er begyndt, hører kaldet til i folden.
  const efterFold = foersteSvar >= 0

  // ── Grænsen er serverens `final_answer`, ikke `underArbejde` ─────────────
  //
  // MÅLT 27/11-2026 på Bjørns sekvens `runde → syntese → fold → slutbesked →
  // runde → syntese`: mellemsyntesen der lå FØR foldet blev teleporteret UD af
  // folden i det øjeblik foldet skete. Den lå i arbejdet mens turen kørte, og
  // stod så pludselig i svaret — fordi `underArbejde` falder til falsk når
  // `finalAnswerStarted` bliver sand, så det samme gennemløb klassificerede
  // blokken efter en anden regel end den den var VIST under.
  //
  // Det er samme fejlklasse som «teleporteringen» beskrevet ovenfor, men den
  // ramte en anden blok: ikke slutbeskeden, men syntesen før den. Kuren er den
  // samme — grænsen må ikke være en funktion af et flag der skifter midt i
  // turen. Er svaret stemplet, hører alt FØR den første `final_answer` til
  // arbejdet, uanset om foldet allerede er sket.
  //
  // Uden et `final_answer`-stempel er grænsen som før: det sidste kald.
  const graense = foersteSvar >= 0 ? foersteSvar - 1 : sidsteKald

  for (let i = 0; i < blokke.length; i++) {
    const b = blokke[i]
    if (!b) continue

    // Tekst før første kald er ARBEJDE, når runtime har stemplet den med en runde og ikke har klassificeret den som leverance
    // (`delivery: terminal`, `code_answer_start`, `phase: final_answer`). Den må ikke skifte ejerskab fordi et kald ankommer
    // senere: klassificeringen hviler på det serveren selv har sagt, ikke på om et værktøjskald følger.
    if (b.type === 'text' && b.roundKey && foersteSvar < 0 && sidsteKald < 0 && !erLeveranceTekst(b)) {
      const tekst = b.text.trim()
      if (tekst) arbejde.push({ slags: 'mellemsvar', tekst, ...(codeLifecycle ? { noegle: ('blokId' in b && b.blokId) || `tekst:${i}` } : {}) })
      continue
    }
    if (i > graense) {
      // En tekst efter et værktøj er først et slutsvar, når serveren sender
      // final_answer_start. Indtil da kan næste runde stadig følge efter.
      if (b.type === 'text' && (underArbejde || explicitProtocol) && foersteSvar < 0 && sidsteKald >= 0) {
        const tekst = b.text.trim()
        if (tekst) arbejde.push({ slags: 'mellemsvar', tekst, ...(codeLifecycle ? { noegle: ('blokId' in b && b.blokId) || `tekst:${i}` } : {}) })
        continue
      }
      // Efter det sidste kald: TEKST er svar. Arbejdsblokke er stadig
      // arbejde — se skillelinjen i hovedkommentaren. Alt andet (fx
      // `tool_use_summary`) falder i svaret, saa intet forsvinder tavst.
      //
      // Undtagelsen er runden EFTER foldet: står blokken efter den første
      // `final_answer`, er den en ny runde brugeren skal se, ikke arbejde
      // der skal skjules. Se `efterFold` ovenfor.
      if (b.type === 'progress' && !efterFold) {
        const sidste = arbejde[arbejde.length - 1]
        if (sidste && sidste.slags === 'spor') sidste.trin.push(b)
        else arbejde.push({ slags: 'spor', trin: [b] })
      } else if (erArbejdsBlok(b) && !efterFold) arbejde.push({ slags: 'blok', blok: b, ...(codeLifecycle ? { noegle: ('blokId' in b && b.blokId) || `blok:${i}` } : {}) })
      else svar.push(b)
      continue
    }

    if (b.type === 'text') {
      // Tomme tekstblokke opstaar under streaming, foer den foerste delta.
      // De maa ikke blive til et tomt mellemsvar med 16px luft om.
      const tekst = b.text.trim()
      if (tekst) arbejde.push({ slags: 'mellemsvar', tekst, ...(codeLifecycle ? { noegle: ('blokId' in b && b.blokId) || `tekst:${i}` } : {}) })
      continue
    }

    if (b.type === 'progress') {
      // Fortsaetter et spor frem for at starte en ny raekke.
      const sidste = arbejde[arbejde.length - 1]
      if (sidste && sidste.slags === 'spor') sidste.trin.push(b)
      else arbejde.push({ slags: 'spor', trin: [b] })
      continue
    }
    // Leverancen løftes UD af arbejdet — se `erLeverance`. Uden dette stod et
    // billede lavet midt i turen begravet i den foldede runde (målt 27/9-2026).
    if (erLeverance(b, venterPaaSlutsvar)) { svar.push(b); continue }
    if (b.type === 'tool_use') kald += 1
    if (b.type === 'thinking' && typeof b.seconds === 'number') sekunder += b.seconds
    arbejde.push({ slags: 'blok', blok: b, ...(codeLifecycle ? { noegle: ('blokId' in b && b.blokId) || `blok:${i}` } : {}) })
  }

  return {
    arbejde,
    svar,
    svarSektioner: sektionerFraSvar(svar, codeLifecycle, faerdig),
    kald,
    sekunder: Math.round(sekunder),
  }
}

/**
 * Del svaret i blokke og runder, så rækkefølgen bevares.
 *
 * Kun `erArbejdsBlok` afgør hvad der er en runde — den SAMME regel som `opdel`
 * bruger til at afgøre hvad der er arbejde. Det er med vilje: en blok der er
 * arbejde inde i folden skal også være en rundelinje uden for den. Ellers
 * tegnes de to steder af hvert sit sprog, og det er netop den divergens Bjørn
 * målte 27/11-2026 (ikon, ur og en løs tænke-linje uden for folden mod én
 * samlet linje inde i den).
 */
/**
 * En svar-sektions identitet.
 *
 * Målt 8/12-2026 (MN-EIU, persistent leveranceidentitet): nøglen faldt tilbage
 * på en POSITIONSTÆLLER (`svar:0`, `svar:1`) når blokken ikke havde `blokId` —
 * og medieblokke har den aldrig, fordi reduceren kun stempler tekst og
 * tænkning. En sen runde der blev indskudt før svaret skubbede tælleren, React
 * remountede fladen, og en åben widget eller et billede blinkede.
 *
 * Medieblokke får derfor deres nøgle fra blokkens EGEN reference —
 * `attachment_id`, `url` eller `tool_use_id` — som er den samme i live-formen
 * og i den persisterede form. Tekst beholder det hidtidige format: live-tekst
 * har `blokId`, og persisteret tekst har en frossen liste, så positionstælleren
 * er stabil dér.
 */
function stabilSektionsNoegle(blokke: readonly ContentBlock[], brugte: Map<string, number>): string {
  const kerne = blokke.map(stabilBlokReference).filter(Boolean).join('|')
  if (kerne) {
    const basis = `svar:${kerne}`
    const n = brugte.get(basis) ?? 0
    brugte.set(basis, n + 1)
    return n === 0 ? basis : `${basis}#${n}`
  }
  // Intet stabilt reference-felt: samme positionstæller som før, så en
  // eksisterende nøgle ikke skifter betydning for ture der allerede er vist.
  const n = brugte.get('__position') ?? 0
  brugte.set('__position', n + 1)
  return `svar:${n}`
}

function stabilBlokReference(b: ContentBlock): string {
  if (b.type === 'text') return b.blokId ? String(b.blokId) : ''
  if (b.type === 'image' || b.type === 'video') {
    const ref = b.attachment_id || b.url || b.tool_use_id || b.filename
    if (ref) return `${b.type}:${ref}`
    return b.src ? `${b.type}:src:${kortHash(b.src)}` : ''
  }
  if (b.type === 'file') {
    const ref = b.attachment_id || b.url || b.tool_use_id || b.filename
    return ref ? `file:${ref}` : ''
  }
  return ''
}

function kortHash(tekst: string): string {
  let h = 2166136261
  for (let i = 0; i < tekst.length; i++) {
    h ^= tekst.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return (h >>> 0).toString(36)
}

function sektionerFraSvar(svar: readonly ContentBlock[], codeLifecycle = false, faerdig = false): SvarSektion[] {
  if (codeLifecycle && svarHarAutoritativeRunder(svar)) return sektionerFraSvarEfterRundeidentitet(svar, faerdig)
  const sektioner: SvarSektion[] = []
  let blokke: ContentBlock[] = []
  let elementer: ArbejdsElement[] = []

  // Svar-sektionerne tælles for sig. `svarSektioner` vokser når en sen runde
  // indskydes, så et indeks i den samlede liste flytter sig og React remounter
  // paragraffen (målt 30/11-2026 i Chromium: både live→gemt og sen-merge tabte
  // svarparagraffen). Tælleren her ændrer sig ikke ved en indskudt runde.
  // Svar-sektionerne tælles for sig. Nøglen kommer fra blokkens EGEN reference
  // (`stabilSektionsNoegle`), ikke fra en positionstæller: en indskudt runde
  // flyttede tælleren, React remountede fladen, og en åben widget eller et
  // billede blinkede (målt 8/12-2026).
  const brugteNoegler = new Map<string, number>()
  const afslutBlokke = () => {
    if (blokke.length === 0) return
    sektioner.push({ slags: 'blokke', blokke, noegle: stabilSektionsNoegle(blokke, brugteNoegler) })
    blokke = []
  }
  const afslutRunde = () => {
    if (elementer.length === 0) return
    sektioner.push({ slags: 'runde', elementer })
    elementer = []
  }

  for (const b of svar) {
    if (!erArbejdsBlok(b)) {
      afslutRunde()
      blokke.push(b)
      continue
    }
    afslutBlokke()
    if (b.type === 'progress') {
      // Fortsætter sporet frem for at starte en ny række — samme greb som i
      // `opdel`, så en runde med ni progress-blokke bliver én linje.
      const sidste = elementer[elementer.length - 1]
      if (sidste && sidste.slags === 'spor') sidste.trin.push(b)
      else elementer.push({ slags: 'spor', trin: [b] })
      continue
    }
    const element: ArbejdsElement = { slags: 'blok', blok: b }
    if (codeLifecycle && starterNyRunde(elementer, element)) afslutRunde()
    elementer.push(element)
  }
  afslutRunde()
  afslutBlokke()
  return sektioner
}

const blokRundeKey = (b: ContentBlock): string | undefined => (b.type === 'thinking' || b.type === 'tool_use' ? b.roundKey : undefined)

/** Alle tænke- og kaldblokke i SVAR-banen (arbejde der kommer efter svaret er begyndt) bærer runtime's `roundKey`? */
function svarHarAutoritativeRunder(svar: readonly ContentBlock[]): boolean {
  let nogen = false
  for (const b of svar) {
    if (b.type !== 'thinking' && b.type !== 'tool_use') continue
    if (!b.roundKey) return false
    nogen = true
  }
  return nogen
}

/**
 * Sene runder (efter at svaret er begyndt) grupperes efter runtime's rundeidentitet, med SAMME regler som arbejdsfoldens `opdelEfterRundeidentitet`:
 * én runde = én linje, forankret ved rundens første KALD; tænkning før kaldet bufres i rundens eget afsnit (den forrige linje bærer «Tænker»);
 * den første sene runde uden en forrige linje i banen får sin linje straks; en runde uden kald får sin linje når visningen er færdig.
 * Uden dette lå hver sen rundes tænkning som en separat «Tænker»-linje under de efterladte linjer.
 */
function sektionerFraSvarEfterRundeidentitet(svar: readonly ContentBlock[], faerdig: boolean): SvarSektion[] {
  const sektioner: SvarSektion[] = []
  const pladser = new Map<string, number>()
  const ventende = new Map<string, ArbejdsElement[]>()
  let blokke: ContentBlock[] = []
  let senesteRunde: number | null = null
  const brugteNoegler = new Map<string, number>()
  const afslutBlokke = () => {
    if (blokke.length === 0) return
    sektioner.push({ slags: 'blokke', blokke, noegle: stabilSektionsNoegle(blokke, brugteNoegler) })
    blokke = []
  }
  // Strækning som i `opdelEfterRundeidentitet`: ingen tekst siden den seneste runde-sektion → samme linje.
  const iStraekning = () => blokke.length === 0 && sektioner.length > 0 && sektioner[sektioner.length - 1]!.slags === 'runde'
  const opretRunde = (key: string, elementer: ArbejdsElement[]) => {
    if (iStraekning()) {
      pladser.set(key, sektioner.length - 1)
      ;(sektioner[sektioner.length - 1] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(...elementer)
      return
    }
    pladser.set(key, sektioner.length)
    senesteRunde = sektioner.length
    sektioner.push({ slags: 'runde', elementer })
  }
  const tilfoej = (plads: number, e: ArbejdsElement) => (sektioner[plads] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
  for (const b of svar) {
    if (!erArbejdsBlok(b)) { blokke.push(b); continue }
    const key = blokRundeKey(b)
    if (!key) {
      // Spor, godkendelser m.m.: hører til den seneste runde hvis der er en.
      if (senesteRunde !== null) { tilfoej(senesteRunde, { slags: 'blok', blok: b }); continue }
      afslutBlokke(); blokke.push(b); continue
    }
    const e: ArbejdsElement = { slags: 'blok', blok: b }
    const plads = pladser.get(key)
    if (plads !== undefined) tilfoej(plads, e)
    else if (b.type === 'tool_use') { afslutBlokke(); opretRunde(key, [...(ventende.get(key) ?? []), e]); ventende.delete(key) }
    else if (senesteRunde === null && ventende.size === 0) { afslutBlokke(); opretRunde(key, [e]) }
    // Situation B i svar-banen: tænkning lige efter tekst (en senere runde efter at svaret er begyndt) fødder linjen straks, som i arbejdsfolden.
    else if (b.type === 'thinking' && (blokke.length > 0 || sektioner[sektioner.length - 1]?.slags === 'blokke')) { afslutBlokke(); opretRunde(key, [...(ventende.get(key) ?? []), e]); ventende.delete(key) }
    else ventende.set(key, [...(ventende.get(key) ?? []), e])
  }
  afslutBlokke()
  if (faerdig) for (const [key, elementer] of ventende) opretRunde(key, elementer)
  return sektioner
}

/**
 * Turens hoved, som en tælling. Formen er Bjørns («thought for x sec»,
 * 22/9-2026) — ikke forlæggets «Thought for a while», som skjuler det eneste
 * tal man vil have. Bruges nu kun når der ikke ER arbejde at fortælle om.
 */
export function turHoved(kald: number, sekunder: number): string {
  const tid = sekunder > 0 ? `Thought for ${sekunder}s` : 'Worked'
  // «0 tool calls» er ikke et tal man vil have — det er en tur der tænkte.
  if (kald === 0) return tid
  return `${tid} · ${kald} tool call${kald === 1 ? '' : 's'}`
}

/* 15/11-2026: her lå `FRASER`, `MAKS_LED` og `led()` — oversættelsen af
   værktøjsfamilier til prosa («læste 6 filer og kørte 3 kommandoer»). Da
   hovedet skiftede til «Arbejdet · 42s», mistede alle tre deres læsere.
   De er fjernet frem for at blive stående: en tabel ingen kalder er
   dokumentation der lyver om hvad koden gør. */

/**
 * Turens hoved, fortalt. Bjørn 23/9-2026: «hvordan forslår du punkt 5 skal
 * se ud?»
 *
 * `turHoved` tæller — «Thought for 90s · 9 tool calls». Det er sandt og
 * intetsigende: ni kald kan være ni filer læst eller ni kommandoer kørt, og
 * de to betyder vidt forskellige ting at læse. Her får arbejdet et sprog.
 *
 * ## Opremsningen er væk (15/11-2026)
 *
 * Før stod der «Kørte 9 kommandoer og læste en fil · 42s». Bjørn: «denne
 * generiske dele af hoved når det er foldet skal væk, skiftet til Arbejdet
 * eller Worked efterfulgt af turens tid». Opremsningen var en gættet
 * oversættelse af værktøjsnavne til prosa, og den læste som en maskinrapport
 * oven over et svar man allerede havde læst. Hovedet er turens RESULTAT, ikke
 * en kvittering for hvad der blev kørt — tiden er det ene tal Bjørn selv bad
 * om (22/9-2026), og den bliver.
 *
 * `familier` og `kald` er stadig parametre: de bærer turen, og en fremtidig
 * form kan få brug for dem. At fjerne dem ville tvinge hvert kaldssted til at
 * ændre signatur for en ændring der kun er i teksten.
 */
export function turFortalt(
  _familier: readonly string[], _kald: number, sekunder: number,
): string {
  return sekunder > 0 ? `Arbejdet · ${sekunder}s` : 'Arbejdet'
}

/* ══════════════════════════════════════════════════════════════════════════
   FASE-PROJEKTIONEN — én liste, hvor blokken bliver på sin plads
   ══════════════════════════════════════════════════════════════════════════

   ## Hvorfor den findes (19/10-2026)

   `opdel` ovenfor returnerer TO arrays: `arbejde` og `svar`. Det er en grænse
   der FLYTTES — og den flyttes ikke bare én gang. Grænsen er indekset for det
   SIDSTE `tool_use`, så:

   - en syntese der lander efter kald 1 ligger i `svar` (den er efter sidste kald)
   - når kald 2 så ankommer, rykker grænsen frem, og SAMME blok hører nu til
     arbejdet — den flytter tilbage

   Målt 19/10-2026: `sammeNode=false`, `mounts foer=0 efter=2`. Teksten er
   identisk i DOM'en før og efter, så ingen tekst-assertion kan se det; kun et
   mount-tal eller `isSameNode` ser det. Det er derfor det har kunnet leve.

   ChatGPT's chat-view har ikke problemet, fordi fasen (`commentary` /
   `final_answer`) er en EGENSKAB på itemet og nøglen er den samme uanset fase:
   React genbruger noden, og teksten bliver bare ved med at strømme ind i den
   samme DOM-node mens søskenden ovenover folder sig sammen.

   ## Reglen her

   Blokken bliver på sin PLADS i rækkefølgen. Kun dens `fase` skifter. Så kan
   rendereren lægge dem som direkte børn af ÉN container, hvor arbejdsdelene
   skjules med `hidden` i stedet for at flyttes — og forælderen er konstant
   hele turen.

   `opdel` bliver stående: den er kontrakten for de 30 tests der beskriver
   HVILKE blokke der er arbejde og hvilke der er svar. Fasen udledes af samme
   regel, så de to kan ikke fortælle to historier.
*/

/** Hvilken side af folden et element hører til. */
export type Fase = 'arbejde' | 'svar'

/** Ét element i den flade, fase-markerede liste.
 *
 * ## Hvorfor der ikke er en `mellemsvar`-slags (målt 19/10-2026)
 *
 * Første udgave kopierede arbejdsteksten ud i `{ slags: 'mellemsvar', tekst }`
 * — ligesom `opdel` gør. Det gjorde fase-skiftet til et TYPE-skift: samme
 * tekst gik fra `mellemsvar` til `blok`, altså en anden komponent for
 * React, og noden blev smidt væk uanset hvor stabil containeren var.
 *
 * Nu er teksten ALTID sin egen `ContentBlock`. Kun `fase` skifter, så
 * rendereren kan bruge ÉN komponent og ÉN nøgle hele turen — og React
 * genbruger noden, præcis som ChatGPT's `phase`-egenskab gør.
 */
export type FaseElement =
  | { fase: Fase; slags: 'blok'; blok: ContentBlock }
  | { fase: Fase; slags: 'spor'; trin: ProgressBlok[] }

export interface FaseProjektion {
  /** Alle elementer i blokkens oprindelige rækkefølge — arbejde og svar blandet. */
  elementer: FaseElement[]
  /** Til turens hoved: «Thought for {sekunder}s · {kald} tool calls». */
  kald: number
  sekunder: number
  /** Er der overhovedet noget at folde? (samme som `arbejde.length > 0`) */
  harArbejde: boolean
}

/**
 * Projektér blok-listen til ÉN fase-markeret liste.
 *
 * Rækkefølgen er blokkens egen — intet flyttes. Fasen følger præcis samme
 * regel som `opdel`: tekst efter det sidste `tool_use` er svar, når
 * `underArbejde` er falsk; ellers er den et mellemsvar i arbejdet.
 */
export function projektion(blokke: readonly ContentBlock[], underArbejde = false, svarLaast = false): FaseProjektion {
  const venterPaaSlutsvar = underArbejde && !svarLaast
  let sidsteKald = -1
  for (let i = 0; i < blokke.length; i++) {
    const b = blokke[i]
    if (b && b.type === 'tool_use') sidsteKald = i
  }

  const elementer: FaseElement[] = []
  let kald = 0
  let sekunder = 0
  let harArbejde = false

  // Ét spor ad gangen: sammenhængende progress-blokke samles, præcis som i
  // `opdel`. Sporet arver fasen fra sin FØRSTE blok — det er den fase hele
  // rækken vises i, og en række kan ikke stå på to sider af folden.
  const skubSpor = (b: ProgressBlok, fase: Fase) => {
    const sidste = elementer[elementer.length - 1]
    if (sidste && sidste.slags === 'spor' && sidste.fase === fase) sidste.trin.push(b)
    else elementer.push({ fase, slags: 'spor', trin: [b] })
    if (fase === 'arbejde') harArbejde = true
  }

  for (let i = 0; i < blokke.length; i++) {
    const b = blokke[i]
    if (!b) continue

    const efterSidsteKald = i > sidsteKald

    if (b.type === 'text') {
      // Tomme tekstblokke opstår under streaming, før den første delta. De må
      // ikke blive til et tomt element med 16px luft om.
      if (!b.text.trim()) continue
      // Tekst efter det sidste kald er først et slutsvar, når serveren sender
      // final_answer_start. Indtil da kan næste runde stadig følge efter.
      //
      // Blokken selv følger med — IKKE en kopi af teksten. Det er hele
      // pointen: når fasen skifter fra 'arbejde' til 'svar', er `blok` det
      // samme objekt, så rendereren kan genbruge DOM-noden i stedet for at
      // bygge en ny. Se `FaseElement` ovenfor.
      //
      // ── SERVERENS SEMANTIK FØRST (Bjørn 26/11-2026) ────────────────────
      //
      // `block.phase` sættes af serveren (`sse_v2_events.py`: 'commentary' |
      // 'final_answer') og er derfor AUTORITATIV: den siger hvad blokken ER,
      // ikke hvor den står. Den læses først, og en blok der har fået sin fase
      // fra serveren kan ALDRIG omklassificeres af en senere blok.
      //
      // Det var fejlen: fasen blev udelukkende udledt af positionen efter
      // sidste `tool_use`. Når en ny runde ankom, flyttede `sidsteKald` sig,
      // og et allerede vist slutsvar tippede tilbage i arbejdet — midt i
      // turen, mens pacen rullede. Det er den «dynamiske semantiske
      // omklassificering» kravet forbyder: samme blok, ny fase, ny visning.
      //
      // Positionsreglen bevares som FALLBACK for blokke uden `phase` — ældre
      // persisterede ture og providers der ikke sender feltet. Den er ikke
      // længere den primære kilde.
      //
      // Fallback'en spejler `opdel`s tre grene. Den sidste halvdel er målt
      // 19/10-2026: `opdel` gør kun en tekst til mellemsvar når der FINDES et
      // kald (`sidsteKald >= 0`). En besked uden værktøjskald er derfor rent
      // svar — også mens turen kører. Uden den halvdel blev en kald-fri tur
      // lagt i arbejdet, hvor den hørte til svaret.
      const fase: Fase = b.phase === 'final_answer'
        ? 'svar'
        : b.phase === 'commentary'
          ? 'arbejde'
          : (efterSidsteKald && (!underArbejde || sidsteKald < 0) ? 'svar' : 'arbejde')
      elementer.push({ fase, slags: 'blok', blok: b })
      if (fase === 'arbejde') harArbejde = true
      continue
    }

    if (b.type === 'progress') {
      // `opdel` lægger ALTID progress i arbejdet — dens progress-gren har
      // ingen fase-betingelse, hverken før eller efter sidste kald. Målt
      // 19/10-2026: `[tool_use, progress×3, text]` gav `blok,spor` mod `blok`.
      // Reglen bevares her, så de to projektioner ikke fordeler forskelligt.
      skubSpor(b, 'arbejde')
      continue
    }

    // Leverancen løftes UD af arbejdet — se `erLeverance`. Uden dette stod et
    // billede lavet midt i turen begravet i den foldede runde (målt 27/9-2026).
    if (erLeverance(b, venterPaaSlutsvar)) {
      elementer.push({ fase: 'svar', slags: 'blok', blok: b })
      continue
    }

    if (b.type === 'tool_use') kald += 1

    // Arbejdsblokke er arbejde uanset hvor de står — en tanke må aldrig tegnes
    // som replik. Alt andet efter sidste kald (fx `tool_use_summary`) falder i
    // svaret, så intet forsvinder tavst.
    const erArbejde = erArbejdsBlok(b) || !efterSidsteKald
    // Sekunderne tælles KUN for tanker FØR sidste kald — samme regel som
    // `opdel`, hvis `continue` i grenen efter sidste kald springer
    // sekunder-linjen over. Målt: `[tool_use, thinking]` gav 3 mod 0. Det er
    // en inkonsistens i `opdel` (en tanke efter sidste kald vises i arbejdet
    // men tælles ikke), og den bevares her, så de to projektioner ikke kan
    // vise to forskellige tal for den samme tur.
    if (!efterSidsteKald && b.type === 'thinking' && typeof b.seconds === 'number') {
      sekunder += b.seconds
    }
    elementer.push({ fase: erArbejde ? 'arbejde' : 'svar', slags: 'blok', blok: b })
    if (erArbejde) harArbejde = true
  }

  return { elementer, kald, sekunder: Math.round(sekunder), harArbejde }
}

const rundeNoegleAf = (e: ArbejdsElement): string | undefined =>
  e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') ? e.blok.roundKey : undefined

/** Alle tænke- og kaldblokke bærer runtime's `roundKey`? Så afgør identiteten grupperingen; ellers bruges den
 *  bagudkompatible udledning (gemte beskeder fra før 1/12-2026, ældre servere). Blandede lister er udledte. */
function harAutoritativeRunder(arbejde: readonly ArbejdsElement[]): boolean {
  let nogen = false
  for (const e of arbejde) {
    if (e.slags !== 'blok' || (e.blok.type !== 'thinking' && e.blok.type !== 'tool_use')) continue
    if (!e.blok.roundKey) return false
    nogen = true
  }
  return nogen
}

/**
 * Gruppering efter RUNTIME's rundeidentitet, ikke efter tekst og antal kald (1/12-2026).
 *
 * Én runde = én linje: tænkning og værktøjskald med samme `roundKey` samles i ét afsnit, uanset hvor teksten ligger imellem.
 * Linjen står der hvor rundens FØRSTE tænke- eller kaldblok stod, og flyttes aldrig: tekst og kald der kommer bagefter
 * bliver i deres egen kronologiske orden, og en tænke-linje fortsætter som kaldslinje med samme node. Teksten (syntesen) er
 * fortsat sit eget afsnit på sin kronologiske plads. Afsnittene er et præfiks-stabilt resultat: tilføjes blokke bagest, ændres
 * intet der allerede er tildelt.
 */
function opdelEfterRundeidentitet(arbejde: readonly ArbejdsElement[], faerdig: boolean): ArbejdsSektion[] {
  const sektioner: ArbejdsSektion[] = []
  const pladser = new Map<string, number>()
  // Tænkning der kommer FØR rundens første kald (og ikke i den allerførste runde) får ingen linje endnu: den er den forrige linjes levende
  // aktivitet («Tænker»), og rundens egen linje står først hvor dens kald står, efter rundens syntese. Rundens tænkning bliver i rundens eget
  // afsnit når linjen opstår, så intet element skifter ejer. En runde der aldrig får et kald, får sin linje når visningen er færdig.
  const ventende = new Map<string, ArbejdsElement[]>()
  let senesteRunde: number | null = null
  // En STRÆKNING er arbejde mellem to synteser (2/12-2026): runder uden tekst imellem er ÉN linje. Identiteten er stadig pr. runde (`roundKey`);
  // kun visningens enhed er strækningen. Ligger den seneste sektion en runde, når den næste rundes første KALD kommer, hører runden til samme sektion. Tænkning før kaldet bufres som før (strækningens linje bærer «Tænker»), så en runde hvis tekst lukker strækningen ikke står i to sektioner.
  const iStraekning = () => sektioner.length > 0 && sektioner[sektioner.length - 1]!.slags === 'runde'
  const opretRunde = (key: string, elementer: ArbejdsElement[]) => {
    if (iStraekning()) {
      pladser.set(key, sektioner.length - 1)
      ;(sektioner[sektioner.length - 1] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(...elementer)
      return
    }
    pladser.set(key, sektioner.length)
    senesteRunde = sektioner.length
    sektioner.push({ slags: 'runde', elementer })
  }
  for (const e of arbejde) {
    if (e.slags === 'mellemsvar') {
      sektioner.push({ slags: 'syntese', tekst: e.tekst, noegle: e.noegle })
      continue
    }
    const key = rundeNoegleAf(e)
    if (key) {
      const plads = pladser.get(key)
      if (plads !== undefined) {
        ;(sektioner[plads] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
      } else if (e.slags === 'blok' && e.blok.type === 'tool_use') {
        opretRunde(key, [...(ventende.get(key) ?? []), e])
        ventende.delete(key)
      } else if (senesteRunde === null && ventende.size === 0) {
        opretRunde(key, [e]) // turens allerførste runde: ingen forrige linje at bære aktiviteten
      } else if (e.slags === 'blok' && e.blok.type === 'thinking' && sektioner[sektioner.length - 1]?.slags === 'syntese') {
        // SITUATION B (2/12-2026): tænkning lige efter en syntese. Den forrige strækning er overdraget af teksten og kan ikke bære aktiviteten, så den nye strækning
        // fødes af tænkningen — ellers er der ingen aktiv linje til kaldet kommer (målt: 4-6 s i harnessen, ca. 5 s pr. runde i den rigtige app).
        opretRunde(key, [...(ventende.get(key) ?? []), e])
        ventende.delete(key)
      } else {
        ventende.set(key, [...(ventende.get(key) ?? []), e])
      }
      continue
    }
    // Spor, godkendelser m.m.: hører til den seneste runde hvis der er en, ellers står de for sig.
    if (senesteRunde !== null) (sektioner[senesteRunde] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
    else sektioner.push({ slags: 'enkelt', element: e })
  }
  if (faerdig) for (const [key, elementer] of ventende) opretRunde(key, elementer)
  return sektioner
}
