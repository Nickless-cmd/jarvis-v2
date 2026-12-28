/**
 * Rundens arbejdstrin — de FAKTISKE kald, ikke en fortegnelse over dem.
 *
 * ## Hvorfor den er et eget modul
 *
 * Bjørn 15/11-2026: «den aktive runde viser processen, afsluttede runder viser
 * resultatet». Rækkevisningen kunne i forvejen fortælle HVAD der blev gjort
 * (én linje, se `toolRound.summarizeRound`), men ikke hvordan arbejdet skred
 * frem: de enkelte trin lå bag folden. Modulet her oversætter rundens
 * `ArbejdsElement[]` til den liste fladen tegner under overskriften.
 *
 * ## Reglen
 *
 * Hvert tool_use er ét trin. Observerede PTC-underkald er selvstændige
 * trin med reference til deres eget hovedkald. Vi udleder aldrig trin af
 * kommandotekst eller af det højeste observerede sekvensnummer.
 *
 * ## Den ærlige fjerde tilstand
 *
 * `status: 'running'` betyder to forskellige ting. Mens runden er AKTIV betyder
 * det «i gang». Når runden ikke længere er aktiv betyder det at kaldet aldrig
 * fik et svar — og så må det ikke se ud som om det lykkedes. `afslutForladteKald`
 * (BlocksRenderer) retter den samme tilstand for bobblevisningen; her får den
 * sit eget udfald, fordi trinnet skal kunne SES som afbrudt frem for at ligne
 * et kald der stadig arbejder.
 */
import type { PtcChild } from './sseProtocol'
import type { ArbejdsElement } from './raekkeModel'
import { describeTool } from './toolRound'

export type TrinStatus = 'done' | 'active' | 'failed' | 'afbrudt' | 'denied' | 'cancelled'

export interface ArbejdsTrin {
  /** `tool_use`-blokkens id fra serveren. Aldrig et indeks: listen må ikke
   *  genopbygges når et trin skifter status midt i en strøm. */
  id: string
  parentId?: string
  /** Menneskets ord for handlingen — «Læste RaekkeTranskript.tsx». */
  tekst: string
  status: TrinStatus
  tool: string
  /** Kort, ærlig tilføjelse når udfaldet ikke er et svar. */
  note?: string
}

export function ptcTrinTekst(child: PtcChild): string {
  return `${child.tool === 'bash' ? 'Bash' : child.detail} · trin ${child.seq}`
}

/**
 * Runde-elementerne → trin, i den rækkefølge de blev kaldt.
 *
 * `aktiv` er rundens tilstand, ikke trinnets: den afgør om et `running`-kald
 * er i gang eller efterladt.
 */
export function arbejdsTrin(elementer: readonly ArbejdsElement[], aktiv: boolean): ArbejdsTrin[] {
  const ud: ArbejdsTrin[] = []
  for (const e of elementer) {
    if (e.slags !== 'blok') continue
    const b = e.blok
    if (b.type !== 'tool_use') continue
    const raa = b.status ?? 'running'
    // `anomali` er husets eget stempel på et kald der aldrig fik et svar
    // (`afslutForladteKald`). Det er den ærlige kilde: persisterede kald bærer
    // ingen `status`, så uden den blev et historisk kald læst som «kører» →
    // «afbrudt» — og kald MED et resultat blev meldt uden (målt 15/11-2026).
    const forladt = b.anomali === 'uden-resultat'
    const status: TrinStatus = raa === 'error'
      ? 'failed'
      : forladt
        ? 'afbrudt'
        : raa === 'running'
          ? (aktiv ? 'active' : 'afbrudt')
          : 'done'
    // Nutid kun for det trin der faktisk kører. Et efterladt kald får
    // datid som de andre — dets tilstand står i `status` og i `note`, ikke i
    // en verbalform der lover at det stadig arbejder.
    const tekst = describeTool(
      b.name, b.input, status === 'active', b.partialJson, b.result, b.status, b.effectClass,
    )
    ud.push({
      id: b.id,
      tekst,
      status,
      tool: b.name,
      ...(status === 'afbrudt' ? { note: 'uden resultat' } : {}),
    })
    for (const child of b.ptcChildren ?? []) {
      const childStatus = child.status === 'done' ? 'done'
        : child.status === 'error' ? (child.failureReason ?? 'failed')
        : child.status === 'running' && status === 'active' && !b.roundComplete ? 'active'
        : 'afbrudt'
      ud.push({
        id: child.id, parentId: b.id, tool: child.tool, tekst: ptcTrinTekst(child),
        status: childStatus,
        ...(childStatus === 'afbrudt' ? { note: 'ukendt udfald' } : {}),
      })
    }
  }
  return ud
}

/** Antal trin der ikke endte med et svar — til den ærlige metatekst. */
export function uafsluttede(trin: readonly ArbejdsTrin[]): number {
  return trin.filter((t) => t.status === 'afbrudt').length
}

/** Antal trin der fejlede. */
export function fejlede(trin: readonly ArbejdsTrin[]): number {
  return trin.filter((t) => t.status === 'failed').length
}

/** Almindelige kald viser kun advarsler, når runden er overdraget.
 *  Underkald er ellers usynlige bag ét script, så de har et eget antal
 *  fra første observation. Scriptets udfald tæller aldrig som et underkald. */
export function trinMeta(trin: readonly ArbejdsTrin[], visUdfald = true): string {
  const underkald = trin.filter(t => t.parentId !== undefined)
  const dele: string[] = []
  if (visUdfald) {
    const kald = underkald.length ? trin.filter(t => t.parentId === undefined) : trin
    const uaf = uafsluttede(kald)
    const fejl = fejlede(kald)
    const navn = underkald.length ? ' kald' : ''
    if (uaf) dele.push(!navn && uaf === kald.length ? 'uden resultat' : `${uaf}${navn} uden resultat`)
    if (fejl) dele.push(`${fejl}${navn} fejlede`)
  }
  if (underkald.length) {
    dele.push(`${underkald.length} underkald`)
    if (visUdfald) {
      const afvist = underkald.filter(t => t.status === 'denied').length
      const afbrudt = underkald.filter(t => t.status === 'cancelled').length
      if (afvist) dele.push(afvist === 1 ? '1 afvist' : afvist + ' afviste')
      if (afbrudt) dele.push(afbrudt === 1 ? '1 afbrudt' : afbrudt + ' afbrudte')
      const fejl = fejlede(underkald)
      const ukendte = uafsluttede(underkald)
      if (fejl) dele.push(`${fejl} fejlede`)
      if (ukendte) dele.push(`${ukendte} med ukendt udfald`)
    }
  }
  return dele.join(' · ')
}
