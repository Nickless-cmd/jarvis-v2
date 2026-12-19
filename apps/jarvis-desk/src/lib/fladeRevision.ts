/**
 * G5 lag 2: klienten for durable flade-revisioner.
 *
 * `core/services/flade_revision.py` er lageret, `flade_revision_rute.py` er
 * HTTP-fladen. Dette er den tredje ende: Desk skal kunne gemme en redigeret
 * flade og hente den tilbage næste gang den vises.
 *
 * ## Hvorfor et gem ikke er et modelkald
 *
 * En slider der rykker, er lokal state — den koster intet. Men uden et gem
 * forsvinder den ved re-render, og brugeren har flyttet noget der ikke findes
 * bagefter. Gemmet er derfor en almindelig POST, ikke en tur gennem modellen:
 * fladen redigerer sig selv, og samtalen er ikke involveret.
 *
 * ## Hvorfor fejl ikke kastes videre
 *
 * Et gem der fejler må ikke ødelægge fladen brugeren sidder med. Funktionen
 * returnerer `null` ved fejl, og kalderen beholder sin lokale state — den er
 * stadig sand indtil videre, den er bare ikke gemt. Det er den ærlige
 * degradering: fladen virker, historikken mangler.
 */
import type { ApiConfig } from './api'
import { apiFetch } from './api'

export interface FladeRevision {
  flade_id: string
  revision: number
  state: Record<string, string | number | boolean>
  /** Fladens form efter en visuel redigering; `null` = kun state ændret. */
  spec?: Record<string, unknown> | null
  created_at: string
}

export interface FladeRevisionPost {
  revision: number
  state: Record<string, string | number | boolean>
  spec?: Record<string, unknown> | null
  created_at: string
  foraelder: number | null
}

/** Fladens bind-navne — grundlaget for hvilke felter der har lokal state. */
export function fladeBinds(state: Record<string, unknown>): string {
  return Object.keys(state).sort().join(',')
}

/**
 * Fladens præsentationsidentitet: hvor den lever, ikke hvad den indeholder.
 *
 * Type + bind-navne beskriver fladens STRUKTUR. To flader med identiske
 * bind-navne er to forskellige flader, og de må ikke dele historik (målt
 * 8/12-2026: den gamle nøgle gjorde præcis det). Identiteten kræver derfor
 * samtalen, beskeden og fladens plads blandt beskedens flader.
 *
 * Uden disse findes ingen entydig identitet — og så gemmer vi intet. Det er
 * den fail-closed retning: hellere ingen historik end forkert historik.
 */
export interface FladeIdentitet {
  sessionId: string
  beskedId: string
  instans: string
}

function _identitetOk(id: FladeIdentitet | undefined): id is FladeIdentitet {
  return !!id && !!id.sessionId.trim() && !!id.beskedId.trim() && !!id.instans.trim()
}

/**
 * Gem en revision. Returnerer den gemte revision, eller `null` hvis gemmet
 * ikke lykkedes — fladen skal ikke vælte af en manglende historik.
 */
export async function gemFladeRevision(
  config: ApiConfig | undefined,
  typ: string,
  state: Record<string, string | number | boolean>,
  opts: {
    workspace?: string
    fladeId?: string
    identitet?: FladeIdentitet
    /** Fladens form efter en visuel redigering. Udelades ved ren state-ændring. */
    spec?: Record<string, unknown>
    /** Revisionen brugeren redigerede oven på. `null` = fladen har ingen historik endnu. */
    expectedBaseRevision?: number | null
    /** Kaldes når serveren afviser fordi grundlaget er forældet (409). */
    onKonflikt?: () => void
    onUtilgaengelig?: () => void
  } = {},
): Promise<FladeRevision | null> {
  if (!config) return null
  if (!_identitetOk(opts.identitet)) {
    opts.onUtilgaengelig?.()
    return null
  }
  try {
    return await apiFetch<FladeRevision>(config, '/flade/revision', {
      method: 'POST',
      body: {
        typ,
        state,
        // Formen efter en visuel redigering. Serveren gemmer den i SAMME
        // revision som state, så en rollback rammer både form og værdier.
        spec: opts.spec ?? null,
        workspace: opts.workspace ?? 'bjorn',
        flade_id: opts.fladeId ?? '',
        session_id: opts.identitet.sessionId,
        besked_id: opts.identitet.beskedId,
        instans: opts.identitet.instans,
        // Grundlaget brugeren redigerede oven på. Uden det kan serveren ikke
        // skelne «brugeren redigerede den nyeste» fra «brugeren redigerede en
        // gammel kopi», og en forældet fane ville overskrive en nyere revision
        // i tavshed. `null` betyder «ingen historik at bygge på».
        expected_base_revision: opts.expectedBaseRevision ?? null,
      },
    })
  } catch (fejl) {
    // En 409 er ikke en tavs fejl: ændringen blev AFVIST fordi nogen har
    // skrevet en nyere revision. Fladen beholder sin lokale state, men
    // konflikten skal kunne ses — ellers ser et tabt gem ud som et gemt gem.
    const kode = (fejl as { statusCode?: number } | null)?.statusCode
    if (kode === 409) {
      opts.onKonflikt?.()
      return null
    }
    opts.onUtilgaengelig?.()
    return null
  }
}

/** Hent seneste revision for en flade, eller `null` hvis den aldrig er redigeret. */
export async function hentFladeRevision(
  config: ApiConfig | undefined,
  typ: string,
  binds: string,
  opts: { workspace?: string; identitet?: FladeIdentitet; onUtilgaengelig?: () => void } = {},
): Promise<FladeRevision | null> {
  if (!config) return null
  if (!_identitetOk(opts.identitet)) {
    opts.onUtilgaengelig?.()
    return null
  }
  try {
    const q = new URLSearchParams({
      typ,
      binds,
      workspace: opts.workspace ?? 'bjorn',
      session_id: opts.identitet.sessionId,
      besked_id: opts.identitet.beskedId,
      instans: opts.identitet.instans,
    }).toString()
    return await apiFetch<FladeRevision | null>(config, `/flade/revision?${q}`)
  } catch {
    opts.onUtilgaengelig?.()
    return null
  }
}

/** Historikken for én flade, nyeste først. */
export async function listFladeRevisioner(
  config: ApiConfig | undefined,
  typ: string,
  binds: string,
  opts: { workspace?: string; limit?: number; identitet?: FladeIdentitet } = {},
): Promise<FladeRevisionPost[]> {
  if (!config || !binds || !_identitetOk(opts.identitet)) return []
  try {
    const q = new URLSearchParams({
      typ,
      binds,
      workspace: opts.workspace ?? 'bjorn',
      limit: String(opts.limit ?? 20),
      session_id: opts.identitet.sessionId,
      besked_id: opts.identitet.beskedId,
      instans: opts.identitet.instans,
    }).toString()
    const svar = await apiFetch<{ revisioner: FladeRevisionPost[] }>(
      config,
      `/flade/revisioner?${q}`,
    )
    return svar.revisioner ?? []
  } catch {
    return []
  }
}
