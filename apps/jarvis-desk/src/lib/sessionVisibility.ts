/**
 * Remote control — er DENNE session synlig uden for Desk? (5/12-2026)
 *
 * Desk er den centrale flade og ser altid alt. Flaget her styrer kun hvad PWA
 * og mobil må bære, og det ligger i databasen — ikke i browserens lager — så
 * en ny enhed ikke arver en gammel indstilling.
 *
 * Standard er slukket. Ingen udløb: tilstanden bliver stående til brugeren
 * selv ændrer den.
 */
import { apiFetch, type ApiConfig } from './api'

export interface RemoteVisibleSvar {
  id: string
  visible: boolean
}

/**
 * Læs tilstanden. `null` betyder «kunne ikke afgøres» — ikke «nej».
 *
 * En klient uden for Desk får 404 på en ikke-delt session, og så er svaret
 * ukendt for den. Fladen skal vise slukket, men ikke påstå at den ved det.
 */
export async function hentRemoteVisible(
  config: ApiConfig | undefined,
  sessionId: string,
): Promise<boolean | null> {
  const sid = (sessionId || '').trim()
  if (!config || !sid) return null
  try {
    const svar = await apiFetch<RemoteVisibleSvar>(
      config,
      `/chat/sessions/${encodeURIComponent(sid)}/remote-visible`,
    )
    return svar?.visible === true
  } catch {
    return null
  }
}

/** Sæt tilstanden. Returnerer den nye værdi, eller `null` hvis kaldet fejlede. */
export async function saetRemoteVisible(
  config: ApiConfig | undefined,
  sessionId: string,
  visible: boolean,
): Promise<boolean | null> {
  const sid = (sessionId || '').trim()
  if (!config || !sid) return null
  try {
    const svar = await apiFetch<RemoteVisibleSvar>(
      config,
      `/chat/sessions/${encodeURIComponent(sid)}/remote-visible`,
      { method: 'PUT', body: { visible } },
    )
    return svar?.visible === true
  } catch {
    return null
  }
}
