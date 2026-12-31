import type { McRun } from './mcTypes'

/**
 * Arbejde skal tale menneske.
 *
 * Et run har ingen titel- og ingen næste-handling-kolonne — kun
 * `text_preview`, `status`, `error`, `model` og tiderne (se McRun).
 * Derfor aflæses menneske-teksten af de felter der FINDES, og intet
 * opfindes: en ukendt status vises rå frem for at blive gættet til en
 * dansk sætning der måske er forkert.
 *
 * «Venter på dig» kan heller ikke aflæses af runnet alene. Den viden
 * bor i godkendelserne (capability-godkendelser bærer `run_id`), så
 * kalderen giver de ventende run-id'er med ind i stedet for at dette
 * modul gætter på en status der ikke findes.
 */

const AFSLUTTEDE = new Set([
  'completed', 'succeeded', 'failed', 'error', 'cancelled', 'interrupted'
])

export function erAktiv(run: McRun): boolean {
  // En afsluttet status vinder over et manglende sluttidspunkt: et
  // completed-run uden finished_at kører ikke stadig (main's isActive).
  if (AFSLUTTEDE.has(String(run.status || '').toLowerCase())) return false
  return !run.finished_at || run.status === 'running' || run.status === 'active'
}

/**
 * Statusser der betyder «den nåede ikke i mål».
 *
 * Samme skelnen som opgaveBadge: `cancelled` er IKKE med — den betyder
 * at nogen stoppede den med vilje. `error` er med, fordi kortets
 * statusfarve allerede behandler den som fejl.
 */
const FEJLEDE = new Set(['failed', 'error', 'interrupted'])

export function erFejlet(run: McRun): boolean {
  return FEJLEDE.has(String(run.status || '').toLowerCase())
}

export interface MenneskeTilstand {
  /** Tilstanden i ét menneske-ord eller to: «Kører nu», «Fejlede» … */
  tilstand: string
  /** Hvad der er næste handling — også når den er «ingen». */
  naeste: string
}

export function menneskeTilstand(run: McRun, venterPaaDig = false): MenneskeTilstand {
  if (venterPaaDig) {
    return {
      tilstand: 'Venter på dig',
      naeste: 'Jarvis kan ikke komme videre uden dit ja eller nej — se Godkend-fanen.'
    }
  }
  const status = String(run.status || '').toLowerCase()
  if (status === 'failed' || status === 'error') {
    const fejl = (run.error ?? '').trim()
    return {
      tilstand: 'Fejlede',
      naeste: fejl || 'Åbn opgaven for at se, hvad der gik galt.'
    }
  }
  if (status === 'interrupted') {
    return {
      tilstand: 'Blev afbrudt',
      naeste: 'Åbn opgaven for at se, hvor den stoppede.'
    }
  }
  if (status === 'cancelled') {
    return { tilstand: 'Stoppet', naeste: 'Ingen handling nødvendig.' }
  }
  if (erAktiv(run)) {
    return {
      tilstand: 'Kører nu',
      naeste: 'Ingen handling nødvendig — Jarvis arbejder.'
    }
  }
  if (status === 'completed' || status === 'done' || status === 'finished') {
    return { tilstand: 'Færdig', naeste: 'Ingen handling nødvendig.' }
  }
  // Ukendt status: vis den som den er. En opfundet dansk oversættelse
  // ville være en påstand om serverens mening, som vi ikke har målt.
  return {
    tilstand: run.status || 'Ukendt tilstand',
    naeste: 'Åbn opgaven for detaljer.'
  }
}

export type ArbejdeGruppe = 'venter' | 'koerer' | 'fejlede' | 'afsluttet'

export interface ArbejdeGruppeMedRuns {
  gruppe: ArbejdeGruppe
  label: string
  runs: McRun[]
}

const GRUPPE_LABEL: Record<ArbejdeGruppe, string> = {
  venter: 'Venter på dig',
  koerer: 'Kører nu',
  fejlede: 'Fejlede eller blev afbrudt',
  afsluttet: 'Afsluttet'
}

/**
 * Gruppér arbejdet efter hvad der kræver et menneske først.
 *
 * Rækkefølgen er hele pointen: det der venter på Bjørn, det der kører
 * og det der fejlede står øverst i hver sin gruppe, så det ikke drukner
 * i afsluttede kort. Inden for en gruppe bevares serverens rækkefølge.
 */
export function grupperArbejde(
  runs: McRun[],
  venterRunIds: ReadonlySet<string> = new Set()
): ArbejdeGruppeMedRuns[] {
  const grupper: Record<ArbejdeGruppe, McRun[]> = {
    venter: [],
    koerer: [],
    fejlede: [],
    afsluttet: []
  }
  for (const run of runs) {
    if (venterRunIds.has(run.run_id)) grupper.venter.push(run)
    else if (erAktiv(run)) grupper.koerer.push(run)
    else if (erFejlet(run)) grupper.fejlede.push(run)
    else grupper.afsluttet.push(run)
  }
  return (Object.keys(GRUPPE_LABEL) as ArbejdeGruppe[])
    .map((gruppe) => ({ gruppe, label: GRUPPE_LABEL[gruppe], runs: grupper[gruppe] }))
    .filter((g) => g.runs.length > 0)
}
