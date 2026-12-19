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
import { projectRounds, type ArbejdsElement, type ArbejdsSektion, type SvarSektion } from './roundPresentation'

// Typerne og al gruppering/placering ejes af projektionen (`roundPresentation.ts`).
export type { ArbejdsElement, ArbejdsSektion, SvarSektion } from './roundPresentation'

export interface RaekkeOpdeling {
  /** Alt der folder sig sammen bag turens hoved, i rækkefølge. */
  arbejde: ArbejdsElement[]
  /** Arbejdet grupperet i synteser og rundelinjer — afledt af projektionen, ikke af adapteren. */
  workLines: ArbejdsSektion[]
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
/**
 * Del en assistent-besked op. Rækkefølgen bevares nøjagtigt — en syntese
 * skal stå mellem de to kald den faktisk stod imellem.
 */
export function opdel(blokke: readonly ContentBlock[], underArbejde = false, faerdig = !underArbejde): RaekkeOpdeling {
  // ALLE placerings-, runde- og grupperingsbeslutninger tages af den delte projektion (Unified Round).
  // `opdel` videregiver kun projektionens resultat i Code Modes form — den afgør intet selv.
  const p = projectRounds({ blocks: blokke, phase: underArbejde || !faerdig ? 'working' : 'settled', viewSettled: faerdig })
  return { arbejde: p.work, workLines: p.workLines, svar: p.answer, svarSektioner: p.answerSections, kald: p.toolCalls, sekunder: p.workSeconds }
}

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

