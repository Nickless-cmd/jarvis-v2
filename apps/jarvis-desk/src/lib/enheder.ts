import { apiFetch, type ApiConfig } from './api'

/**
 * Enheder — desk-siden af enhedsregistret (core/runtime/db_devices.py,
 * 19/9-2026, efter Codex' fjernstyring).
 *
 * Kaldene tager selv imod 400/403/404/412/429: `apiFetch` gør ellers en 403
 * til «HTTP 403» og en 429 til «Rate-limited», og her ER serverens forklaring
 * pointen («Forkert totrinskode.», «Slå totrinsbekræftelse til først …»).
 */
export interface Enhed { id: string; type: 'telefon' | 'computer'; navn: string; platform: string; oprettet: number; sidst_set: number }
export interface EnhedsOverblik {
  enheder: Enhed[]
  kraev_aktivt: boolean
  denne: { type: 'telefon' | 'computer' | 'ukendt'; tilfoejet: boolean; kode_tilladt: boolean }
}

type Svar<T> = { ok: true; data: T } | { ok: false; fejl: string }

async function kald<T>(config: ApiConfig, sti: string, init: { method?: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: unknown } = {}): Promise<Svar<T>> {
  try {
    const r = await apiFetch<{ status: number; body: Record<string, unknown> }>(config, sti, {
      ...init,
      acceptedStatuses: [400, 401, 403, 404, 409, 412, 429],
      responseHandler: async (res) => ({ status: res.status, body: await res.json().catch(() => ({})) }),
    })
    if (r.status >= 400) {
      const d = r.body.detail ?? r.body.error
      return { ok: false, fejl: typeof d === 'string' ? d : `Serveren sagde nej (${r.status})` }
    }
    return { ok: true, data: r.body as T }
  } catch (e) {
    return { ok: false, fejl: e instanceof Error ? e.message : 'Kunne ikke nå serveren' }
  }
}

/** Desk-installationens eget app-id, fra Electron-broen. "" i en browser.
 *
 *  Serveren læser normalt id'et ud af tokenets `app_id`-claim. Bjørns token
 *  har den ikke — claim'en sættes kun af Google-login-flowet, og hans token er
 *  ældre. Uden det her kunne han ikke tænde reglen fra den computer han sad
 *  ved, og beskeden bad ham om netop dét. */
export async function appId(): Promise<string> {
  try {
    // `config`, ikke `settings` — navnet står i electron/preload.ts.
    // Et forkert navn ville give en tavst tom streng, og fejlen ville se ud
    // som om serveren stadig manglede app-id'et.
    const bro = (window as unknown as {
      jarvisDesk?: { config?: { get?: () => Promise<{ appId?: string }> } }
    }).jarvisDesk
    const s = await bro?.config?.get?.()
    return String(s?.appId ?? '')
  } catch {
    return ''   // ingen bro (browser/test) — serveren falder tilbage på claim'en
  }
}

export const hentEnheder = (c: ApiConfig) => kald<EnhedsOverblik>(c, '/api/auth/enheder')
export const fjernEnhed = (c: ApiConfig, id: string) => kald<{ ok: boolean }>(c, `/api/auth/enheder/${encodeURIComponent(id)}`, { method: 'DELETE' })
/** Serveren udsteder et FRISKT token med `app_id` i claim'en når enheden
 *  tilføjes — begge faktorer er brugt dér, og kontrollen læser kun claim'en.
 *
 *  Uden det var enheden tilføjet men usynlig: registreringen har haft en
 *  fallback til kroppen siden 20/9, men `maa_bruge_kode` har aldrig haft en.
 *  Målt 29/9-2026 med enheden aktiv i registret:
 *
 *      maa_bruge_kode(app_id: "e74bd42a-…")  ->  true
 *      maa_bruge_kode(app_id: "")            ->  false   <- det tokenet gav
 *
 *  Feltet er valgfrit: en ældre server svarer uden, og så er alt som før. */
export interface MedNytToken { token?: string; expires_at?: string }

export interface BrowserAnmodning {
  id: string
  app_id: string
  navn: string
  status: 'pending' | 'approved' | 'denied' | 'expired'
  oprettet: number
  udloeber: number
}

const BROWSER_DEVICE_KEY = 'jarvis-desk:browser-device-id'

/** Stabil, lokal browser-identitet. Den giver ingen adgang i sig selv; Desk
 * skal godkende den, før serveren binder den til et token. */
export function browserDeviceId(): string {
  try {
    const existing = localStorage.getItem(BROWSER_DEVICE_KEY)
    if (existing?.startsWith('web-')) return existing
    const random = globalThis.crypto?.randomUUID?.()
      ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
    const id = `web-${random}`
    localStorage.setItem(BROWSER_DEVICE_KEY, id)
    return id
  } catch {
    return `web-ephemeral-${Date.now().toString(36)}`
  }
}

export const anmodOmBrowserAdgang = (c: ApiConfig, navn: string) =>
  kald<{ request_id: string; state: string; expires_in: number }>(
    c, '/api/auth/enheder/browser-anmodning',
    { method: 'POST', body: { app_id: browserDeviceId(), navn } },
  )

export const hentBrowserAnmodningStatus = (c: ApiConfig, requestId: string) =>
  kald<{ state: string } & MedNytToken>(
    c, `/api/auth/enheder/browser-anmodning/${encodeURIComponent(requestId)}`,
  )

export const hentBrowserAnmodninger = (c: ApiConfig) =>
  kald<{ anmodninger: BrowserAnmodning[] }>(c, '/api/auth/enheder/browser-anmodninger')

export const afgoerBrowserAnmodning = (c: ApiConfig, requestId: string, godkend: boolean) =>
  kald<{ ok: boolean; state: string }>(
    c, `/api/auth/enheder/browser-anmodning/${encodeURIComponent(requestId)}/beslutning`,
    { method: 'POST', body: { godkend } },
  )

export const tilfoejDenneComputer = async (c: ApiConfig, totp: string, navn: string) =>
  kald<Enhed & MedNytToken>(c, '/api/auth/enheder/denne-computer',
    { method: 'POST', body: { totp, navn, app_id: await appId() } })
export const saetEnhedsKrav = async (c: ApiConfig, aktiv: boolean, totp: string, navn: string) =>
  kald<{ ok: boolean } & MedNytToken>(c, '/api/auth/enheds-krav',
    { method: 'PUT', body: { aktiv, totp, navn, app_id: await appId() } })
export const opretParring = (c: ApiConfig, totp: string) =>
  kald<{ code: string; expires_in: number }>(c, '/api/auth/pair/create', { method: 'POST', body: { totp } })
