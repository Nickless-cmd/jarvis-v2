/**
 * Rundemodellen: hvilken runde hører en blok til, og hvad er rundens tilstand? (1/12-2026)
 *
 * Ren funktion af den KOMPLETTE blokliste. Den kender hverken pacing eller visning: præsentationen skal
 * kende hele runtime-tilstanden, men koordinere sin FREMKOMST med pacingen separat (se `visuelFront`).
 *
 * ## To slags identitet, tydeligt adskilt
 *
 *  - `autoritativ`: runtime mintede `roundKey` ved rundens fødsel (`<run>:round:<n>`). Den bæres af blokkene,
 *    overlever replay og persistens, og ændres aldrig. Ejerskab afgøres ved fødslen, aldrig af en senere blok.
 *  - `udledt`: bagudkompatibel udledning for beskeder uden `roundKey` (alt gemt før 1/12-2026, og ældre servere).
 *    Deterministisk, men TVETYDIG: i virkelige gemte data følger et nyt kald direkte efter et resultat i 42 % af
 *    tilfældene, og der kan parallelle kald og to runder uden tænkning imellem ikke skelnes. Reglen er derfor
 *    «en tænkning eller tekst efter værktøjsarbejde begynder en ny runde; kald i træk er én runde». Nøglen har
 *    præfikset `udledt:` så den aldrig kan forveksles med en autoritativ.
 *
 * Tekst før første kald er ARBEJDE (en del af runden), medmindre serveren eksplicit har klassificeret den som
 * leverance (`delivery === 'terminal'` eller `code_answer_start`). Uafklaret tekst er arbejde.
 */
import type { ContentBlock } from './sseProtocol'

export type RundeKilde = 'autoritativ' | 'udledt'
export interface RundeTilknytning { noegle: string; kilde: RundeKilde }

/** Hvad runden GØR lige nu — adskilt fra identitet (`noegle`) og beskrivelse (som præsentationen udleder af kald, `working_step` og etiket).
 *  Gør det muligt at skifte beskrivelse i nutid under aktiviteten og først ved `faerdig` skifte til datid. */
export type RundeAktivitet = 'taenker' | 'vaerktoej' | 'venter' | 'faerdig' | 'afbrudt'

export interface RundeTilstand {
  noegle: string
  kilde: RundeKilde
  /** Indeks i blokkelisten for alle blokke i runden, i kronologisk orden. */
  blokIndeks: number[]
  vaerktoejer: string[]
  /** Værktøjernes MEKANISKE afslutning. Siger intet om tænkning eller syntese. */
  mekaniskFaerdig: boolean
  /** En åben tænkeblok (uden `seconds`) i runden mens turen streamer: modellen tænker endnu. */
  taenkerUnderVejs: boolean
  /** Turen er slut, men et kald kørte stadig eller en tanke stod åben. */
  afbrudt: boolean
  /** Noget er begyndt EFTER runden (ny runde, tekst eller leverance) i den komplette liste — uanset hvor langt
   *  visningen er nået. Rundens egen livscyklus er slut når dens efterfølger findes, ikke når den ses. */
  efterfoelgerFindes: boolean
  /** Afledt af felterne ovenfor, i prioriteret rækkefølge: afbrudt › (turen slut | efterfølger findes) › tænker › værktøj › venter. */
  aktivitet: RundeAktivitet
}

export const erLeverance = (b: ContentBlock) => b.type === 'text'
  && (b.delivery === 'terminal' || b.code_answer_start === true || b.phase === 'final_answer')
const erRundeblok = (b: ContentBlock | undefined): b is ContentBlock =>
  !!b && (b.type === 'thinking' || b.type === 'tool_use' || (b.type === 'text' && !erLeverance(b)))
const nøgleOf = (b: ContentBlock): string | undefined =>
  b.type === 'text' || b.type === 'thinking' || b.type === 'tool_use' ? b.roundKey : undefined

/** Runde pr. blok (`null` = ikke en rundeblok: leverance, billede, fil, approval ...). Længde = blocks.length. */
export function tildelRunder(blocks: readonly (ContentBlock | undefined)[]): (RundeTilknytning | null)[] {
  const ud: (RundeTilknytning | null)[] = []
  let ordinal = 0
  let senesteNoegle: string | undefined
  let senesteKilde: RundeKilde = 'udledt'
  let efterVaerktoej = false
  let harRunde = false
  for (const b of blocks) {
    if (!erRundeblok(b)) { ud.push(null); continue }
    const autoritativ = nøgleOf(b)
    if (autoritativ) {
      senesteNoegle = autoritativ; senesteKilde = 'autoritativ'; harRunde = true
      efterVaerktoej = b.type === 'tool_use'
      ud.push({ noegle: autoritativ, kilde: 'autoritativ' })
      continue
    }
    if (senesteKilde === 'autoritativ' && senesteNoegle) {
      // En blok uden eget id mellem autoritative blokke arver den forrige: ejerskabet flyttes aldrig bagud.
      efterVaerktoej = b.type === 'tool_use'
      ud.push({ noegle: senesteNoegle, kilde: 'autoritativ' })
      continue
    }
    if (harRunde && efterVaerktoej && b.type !== 'tool_use') ordinal += 1
    harRunde = true
    efterVaerktoej = b.type === 'tool_use'
    ud.push({ noegle: `udledt:${ordinal}`, kilde: 'udledt' })
  }
  return ud
}

/** Rundernes tilstand i kronologisk orden. `streaming` = turen er ikke slut. */
export function rundeTilstande(blocks: readonly (ContentBlock | undefined)[], streaming: boolean): RundeTilstand[] {
  const tilknyt = tildelRunder(blocks)
  const kort = new Map<string, RundeTilstand>()
  const rækkefølge: RundeTilstand[] = []
  blocks.forEach((b, i) => {
    const t = tilknyt[i]
    if (!b || !t) return
    let r = kort.get(t.noegle)
    if (!r) {
      r = { noegle: t.noegle, kilde: t.kilde, blokIndeks: [], vaerktoejer: [], mekaniskFaerdig: true, taenkerUnderVejs: false, afbrudt: false, efterfoelgerFindes: false, aktivitet: 'venter' }
      kort.set(t.noegle, r); rækkefølge.push(r)
    }
    r.blokIndeks.push(i)
    if (b.type === 'tool_use') {
      r.vaerktoejer.push(b.id)
      const faerdig = t.kilde === 'autoritativ' ? !!b.roundComplete : (b.status ?? 'running') !== 'running'
      if (!faerdig) r.mekaniskFaerdig = false
      if (!streaming && (b.status ?? 'running') === 'running') r.afbrudt = true
    }
    if (b.type === 'thinking' && b.seconds == null) {
      if (streaming) r.taenkerUnderVejs = true
      else r.afbrudt = true
    }
  })
  // Efterfølger: en blok (af nogen art, ikke et resultat) efter rundens SIDSTE blok der ikke selv hører til runden.
  for (const r of rækkefølge) {
    const sidste = r.blokIndeks[r.blokIndeks.length - 1]!
    for (let i = sidste + 1; i < blocks.length; i++) {
      const b = blocks[i]
      if (!b || b.type === 'tool_use_summary') continue
      if (tilknyt[i]?.noegle === r.noegle) continue
      // En senere rundes TÆNKNING er ikke en efterfølger: den er stadig rundens egen aktivitet set fra linjen (modellen tænker videre, linjen står
      // i nutid som «Tænker»). Først en tekst, et kald eller en leverance afløser den.
      if (b.type === 'thinking') continue
      r.efterfoelgerFindes = true
      break
    }
  }
  for (const r of rækkefølge) {
    r.aktivitet = r.afbrudt ? 'afbrudt'
      : (!streaming || r.efterfoelgerFindes) && r.mekaniskFaerdig && !r.taenkerUnderVejs ? 'faerdig'
        : r.taenkerUnderVejs ? 'taenker'
          : !r.mekaniskFaerdig ? 'vaerktoej' : 'venter'
  }
  return rækkefølge
}

/**
 * Er rundens efterfølger FAKTISK BEGYNDT at blive set? Runtime ved at efterfølgeren findes (`efterfoelgerFindes`) fra modtagelsen;
 * overdragelsen hører til det visuelle øjeblik: første blok efter runden i det VISTE præfiks, og for tekst først når mindst ét tegn er
 * frigivet. `synlige` er præfikset af den komplette liste som visningens front har nået (samme indeks).
 */
export function efterfoelgerSynlig(
  komplette: readonly (ContentBlock | undefined)[],
  synlige: readonly (ContentBlock | undefined)[],
  runde: RundeTilstand,
): boolean {
  const tilknyt = tildelRunder(komplette)
  const sidste = runde.blokIndeks[runde.blokIndeks.length - 1]!
  for (let i = sidste + 1; i < synlige.length; i++) {
    const b = synlige[i]
    if (!b || b.type === 'tool_use_summary') continue
    if (tilknyt[i]?.noegle === runde.noegle) continue
    if (b.type === 'thinking') continue // se `efterfoelgerFindes`
    if (b.type === 'text' && b.text.trim().length === 0) continue
    return true
  }
  return false
}

/**
 * Én visningslinje kan rumme flere runder (en strækning arbejde mellem to synteser, 2/12-2026). Tilstanden for linjen samles af rundernes egne:
 * mekanisk færdig når ALLE er det, tænker/afbrudt når NOGEN er det, og efterfølgeren er den SIDSTE rundes (en senere runde med kald ville selv være en
 * del af strækningen). `noegle` er den sidste rundes, fordi `efterfoelgerSynlig` bruger den til at skelne rundens egne blokke fra efterfølgerens.
 */
export function samlRunder(runder: readonly RundeTilstand[], streaming: boolean): RundeTilstand | undefined {
  if (runder.length === 0) return undefined
  if (runder.length === 1) return runder[0]
  const sidste = runder[runder.length - 1]!
  const ud: RundeTilstand = {
    noegle: sidste.noegle,
    kilde: sidste.kilde,
    blokIndeks: runder.flatMap((r) => r.blokIndeks).sort((a, b) => a - b),
    vaerktoejer: runder.flatMap((r) => r.vaerktoejer),
    mekaniskFaerdig: runder.every((r) => r.mekaniskFaerdig),
    taenkerUnderVejs: runder.some((r) => r.taenkerUnderVejs),
    afbrudt: runder.some((r) => r.afbrudt),
    efterfoelgerFindes: sidste.efterfoelgerFindes,
    aktivitet: 'venter',
  }
  ud.aktivitet = ud.afbrudt ? 'afbrudt'
    : (!streaming || ud.efterfoelgerFindes) && ud.mekaniskFaerdig && !ud.taenkerUnderVejs ? 'faerdig'
      : ud.taenkerUnderVejs ? 'taenker'
        : !ud.mekaniskFaerdig ? 'vaerktoej' : 'venter'
  return ud
}
