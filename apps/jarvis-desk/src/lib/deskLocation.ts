// Desktop geolocation: opt-in lokation til presence. IP (by-niveau), manuel
// adresse (geocodet via main → gemt lokalt), eller browser Geolocation API.
// Nominatim/ip-api kaldes via jarvisDesk.geo-broen (main sætter User-Agent).

import { apiFetch } from './api'
import { readBrowserConfig } from './browserConfig'

export type LocationMode = 'off' | 'ip' | 'manual' | 'browser'

export interface DeskLocationPayload {
  lat: number
  lon: number
  label: string
  source: 'ip' | 'manual' | 'browser'
  precision: 'city' | 'precise'
}

const MODE_KEY = 'jarvis-desk:loc-mode'
const MANUAL_KEY = 'jarvis-desk:loc-manual'

export function parseMode(raw: string | null): LocationMode {
  return raw === 'ip' || raw === 'manual' || raw === 'browser' ? raw : 'off'
}

export function loadMode(): LocationMode {
  try { return parseMode(localStorage.getItem(MODE_KEY)) } catch { return 'off' }
}
export function saveMode(m: LocationMode): void {
  try { localStorage.setItem(MODE_KEY, m) } catch { /* noop */ }
}

export function loadManual(): { lat: number; lon: number; label: string } | null {
  try {
    const raw = localStorage.getItem(MANUAL_KEY)
    if (!raw) return null
    const v = JSON.parse(raw) as { lat?: number; lon?: number; label?: string }
    if (typeof v.lat === 'number' && typeof v.lon === 'number') {
      return { lat: v.lat, lon: v.lon, label: v.label ?? '' }
    }
    return null
  } catch { return null }
}
export function saveManual(v: { lat: number; lon: number; label: string }): void {
  try { localStorage.setItem(MANUAL_KEY, JSON.stringify(v)) } catch { /* noop */ }
}

interface GeoBridge {
  geocode: (a: string) => Promise<{ lat: number; lon: number; label: string } | null>
  reverse: (lat: number, lon: number, precise: boolean) => Promise<string>
  ip: () => Promise<{ lat: number; lon: number; label: string } | null>
}
function electronBridge(): GeoBridge | undefined {
  return (window as unknown as { jarvisDesk?: { geo?: GeoBridge } }).jarvisDesk?.geo
}

/** Web/PWA: samme opslag via API'ets /geo-ruter. INGEN ip — ip-api uden
 *  klient-IP giver serverens adresse, ikke klientens (separat opgave). */
const webGeo: Pick<GeoBridge, 'geocode' | 'reverse'> = {
  async geocode(address) {
    try {
      const r = await apiFetch<{ lat: number; lon: number; label: string }>(
        readBrowserConfig(), `/geo/search?q=${encodeURIComponent(address)}`, { retries: 0 })
      return typeof r?.lat === 'number' && typeof r?.lon === 'number'
        ? { lat: r.lat, lon: r.lon, label: r.label ?? '' } : null
    } catch { return null }
  },
  async reverse(lat, lon, precise) {
    try {
      const r = await apiFetch<{ label?: string }>(
        readBrowserConfig(), `/geo/reverse?lat=${lat}&lon=${lon}&precise=${precise}`, { retries: 0 })
      return r?.label ?? ''
    } catch { return '' }
  },
}

/** Kæde: Electron-broen når den findes (uændret sti), ellers API'et. */
function geoBridge(): { geocode: GeoBridge['geocode']; reverse: GeoBridge['reverse']; ip?: GeoBridge['ip'] } {
  return electronBridge() ?? webGeo
}

/** Geocode en adresse via main-broen og gem den som manuel lokation. */
export async function geocodeAndSaveManual(address: string): Promise<{ lat: number; lon: number; label: string } | null> {
  const r = await geoBridge().geocode(address)
  if (r) saveManual(r)
  return r ?? null
}

function browserPosition(): Promise<GeolocationPosition | null> {
  return new Promise((resolve) => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) { resolve(null); return }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve(pos),
      () => resolve(null),
      { enableHighAccuracy: false, maximumAge: 300000, timeout: 10000 },
    )
  })
}

const FALLBACK_LAT = 38.883333
const FALLBACK_LON = -77.0
function isElectronFallback(lat: number, lon: number): boolean {
  return Math.abs(lat - FALLBACK_LAT) < 1e-4 && Math.abs(lon - FALLBACK_LON) < 1e-4
}

/** Hent lokation efter valgt metode. null = ingen (off / fejl). */
export async function getDesktopLocation(mode: LocationMode): Promise<DeskLocationPayload | null> {
  if (mode === 'off') return null
  if (mode === 'ip') {
    const r = await geoBridge().ip?.()
    return r ? { ...r, source: 'ip', precision: 'city' } : null
  }
  if (mode === 'manual') {
    const m = loadManual()
    return m ? { ...m, source: 'manual', precision: 'precise' } : null
  }
  // browser
  const pos = await browserPosition()
  if (!pos) return null
  const { latitude, longitude, accuracy } = pos.coords
  // Electron uden GOOGLE_API_KEY svarer med en HARDKODET standard-position
  // (38.883333, -77.0 — Arlington, VA), ikke et rigtigt fix. Målt 18/10-2026:
  // desk meldte netop de koordinater som «precise», 6.500 km fra Svendborg.
  // En browser-position er derfor kun brugbar hvis den kan NAVNGIVES: kan
  // reverse-geocoden ikke sætte et sted på den, melder vi intet. Et gæt der
  // kalder sig «precise» er værre end ingen lokation — samme fejlklasse som
  // IP-opslaget, der blev kasseret server-side.
  if (typeof accuracy === 'number' && accuracy > 50_000) return null
  // Fallbacken afvises UANSET accuracy: Electron kan mærke den med lav accuracy,
  // og reverse-geocoden vil gerne navngive Arlington.
  if (isElectronFallback(latitude, longitude)) return null
  const label = (await geoBridge().reverse(latitude, longitude, true)) || ''
  if (!label) return null
  return { lat: latitude, lon: longitude, label, source: 'browser', precision: 'precise' }
}
