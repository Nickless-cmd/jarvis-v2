import { apiFetch } from './api'
import type { ApiConfig } from './api'

/**
 * Kommentartråden på en sideopgave — den fælles faglige diskussion.
 *
 * ## Hvorfor et eget modul (3/12-2026)
 *
 * Tråden har sin egen livscyklus og sin egen grænse: den er SAMTALE, ikke
 * opgavens indhold. `sideTasksApi` handler om at oprette, redigere og lukke
 * opgaver — det er mutationer af opgaven selv. Kommentarer kan præcis ikke
 * gøre det, og ved at holde dem i en anden fil er den forskel synlig i
 * import-linjen hos den der læser koden, ikke kun i en docstring.
 *
 * ## Hvorfor det er samme tråd som Nexus skriver i
 *
 * Begge veje rammer `nexus_task_comments`. Et svar her lander altså dér en
 * ekstern samarbejdspartner læser — det er forskellen på en samtale og en
 * afleveringskanal.
 */

/** Én kommentar i tråden. Aldrig et felt fra opgave-recorden. */
export interface SideTaskKommentar {
  comment_id: string
  side_task_id: string
  /** Verificeret afsender: `jarvis`, ejerens id, eller `external:<navn>`. */
  principal_id: string
  kind: string
  body: string
  evidence_refs: string[]
  /** Id på den kommentar dette er et svar på. Tom = ny tråd. */
  reply_to: string
  created_at: string
}

/** Tråden på én sideopgave, ældste først. */
export async function hentKommentarer(
  config: ApiConfig, id: string, limit = 100,
): Promise<SideTaskKommentar[]> {
  const d = await apiFetch<{ kommentarer?: SideTaskKommentar[] }>(
    config,
    `/cowork/side-tasks/${encodeURIComponent(id)}/kommentarer?limit=${limit}`,
    { retries: 0 },
  )
  return d.kommentarer ?? []
}

/**
 * Gem et indlæg i tråden.
 *
 * `som: 'jarvis'` skriver som Jarvis i stedet for som den indloggede ejer.
 * Serveren verificerer identiteten og accepterer kun de to kendte afsendere —
 * en ukendt værdi falder tilbage til ejeren frem for at opfinde en principal.
 */
export async function skrivKommentar(
  config: ApiConfig, id: string, body: string,
  opts: { som?: 'jarvis'; reply_to?: string; kind?: string; evidence_refs?: string[] } = {},
): Promise<SideTaskKommentar> {
  const payload: Record<string, unknown> = { body }
  if (opts.som) payload.som = opts.som
  if (opts.reply_to) payload.reply_to = opts.reply_to
  if (opts.kind) payload.kind = opts.kind
  if (opts.evidence_refs?.length) payload.evidence_refs = opts.evidence_refs
  const r = await apiFetch<{ status?: string; kommentar?: SideTaskKommentar; detail?: string }>(
    config,
    `/cowork/side-tasks/${encodeURIComponent(id)}/kommentarer`,
    { method: 'POST', body: payload as Record<string, string> },
  )
  if (r?.status !== 'ok' || !r.kommentar) {
    throw new Error(r?.detail || 'Kunne ikke gemme kommentaren')
  }
  return r.kommentar
}
