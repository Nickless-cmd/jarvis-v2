import { apiFetch } from "./apiClient"
import type { ApiConfig } from "./types"

// Fase 3 slice 1: hvem-kan-se-hvad for chat_document paa mobilen.
// Serveren er sandheden (who-can-see); mobilen viser kun, og privat er
// standard uden modtagerliste. Fremmed konto ser aldrig andres status:
// ruten svarer kun for kalderens eget dokument.
export interface SharingRecipient {
  user_id: string
  role?: string
  expires_at?: string | null
}
export interface WhoCanSee {
  visibility: "private" | "shared" | "guest"
  recipients: SharingRecipient[]
  expires_at: string | null
  generation?: number
  revoked_at?: string | null
}
export interface RevokeReceipt {
  status: string
  already_seen_count: number
  surfaces: Record<string, string>
  generation?: number
  revoked_generation?: number
  note?: string
}

export async function fetchWhoCanSee(config: ApiConfig, itemId: string): Promise<WhoCanSee> {
  const raw = await apiFetch<Record<string, unknown>>(
    config, `/family/sharing/who-can-see?item_id=${encodeURIComponent(itemId)}`)
  const vis = raw?.visibility
  return {
    visibility: vis === "shared" || vis === "guest" ? vis : "private",
    recipients: Array.isArray(raw?.recipients)
      ? (raw.recipients as SharingRecipient[]).filter((r) => r && typeof r.user_id === "string")
      : [],
    expires_at: typeof raw?.expires_at === "string" ? raw.expires_at : null,
    generation: typeof raw?.generation === "number" ? raw.generation : undefined,
    revoked_at: typeof raw?.revoked_at === "string" ? raw.revoked_at : null,
  }
}

export async function revokeSharing(config: ApiConfig, itemId: string): Promise<RevokeReceipt> {
  const raw = await apiFetch<Record<string, unknown>>(
    config, `/family/sharing/revoke?item_id=${encodeURIComponent(itemId)}`, { method: "POST" })
  return {
    status: String(raw?.status ?? ""),
    already_seen_count: Number(raw?.already_seen_count ?? 0),
    surfaces: (raw?.surfaces as Record<string, string>) ?? {},
    generation: typeof raw?.generation === "number" ? raw.generation : undefined,
    revoked_generation: typeof raw?.revoked_generation === "number" ? raw.revoked_generation : undefined,
    note: typeof raw?.note === "string" ? raw.note : undefined,
  }
}

/** Dansk visningstekst. Gaest viser altid udloeb; udloebet vises lukket. */
export function sharingLabel(s: WhoCanSee, now: Date = new Date()): string {
  if (s.visibility === "private" || s.recipients.length === 0) return "Privat — kun dig"
  const navne = s.recipients.map((r) => r.user_id).join(", ")
  const udloeb = s.recipients.map((r) => r.expires_at).filter(Boolean).sort()[0] ?? s.expires_at
  if (udloeb && new Date(udloeb) <= now) return "Delt — udløbet, adgang lukket"
  const art = s.visibility === "guest" ? "Gæst" : "Delt med"
  return udloeb ? `${art} ${navne} · udløber ${udloeb.slice(0, 10)}` : `${art} ${navne}`
}

/** Kvitteringstekst: tavs succes er forbudt, ikke-registrerede flader navngives. */
export function revokeReceiptLabel(r: RevokeReceipt, offlineRemoved: number): string {
  const flader = Object.entries(r.surfaces).map(([n, v]) => `${n}: ${v}`).join(", ")
  return `Tilbagekaldt. ${r.already_seen_count} havde allerede set den. Offline-kø: ${offlineRemoved} fjernet. Flader: ${flader || "ingen"}. Allerede set kan ikke usynliggøres.`
}
