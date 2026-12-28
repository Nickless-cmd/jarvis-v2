import { isSettingsZone, openSettingsModal } from './settingsModal'

/** Navigation for Arbejde. Old zone names remain accepted because Jarvis,
 * command search and older clients can still open a specific panel:
 * operational zones stay in Arbejde, while settings zones open the standalone
 * Settings modal on top of the current surface. */
export type Zone =
  | 'mc' | 'opgaver' | 'rutiner' | 'agentPool' | 'capacity' | 'integrations' | 'notifikationer'
  | 'general' | 'account' | 'workspace' | 'jarvis' | 'system' | 'about'
  | 'marketplace' | 'cheapLane' | 'providers'
  | 'konto' | 'privacy' | 'notifications' | 'appearance' | 'sprog'
  | 'location' | 'presence' | 'memory' | 'connections'
  | 'central' | 'jarvisMind' | 'settings' | 'household'

/** Arbejde-fanens punkter (06/12-2026: adskilt fra brugerindstillinger).
 *  Indeholder udelukkende operationelt arbejde, drift og systemobservation.
 *  Bruger- og systemindstillinger bor i den selvstændige SettingsModal. */
export const COWORK_ZONES: ReadonlyArray<{
  id: Zone; label: string; icon: string; group: string; ownerOnly?: boolean
}> = [
  { id: 'mc', label: 'Mission Control', icon: 'LayoutDashboard', group: 'Arbejde' },
  { id: 'workspace', label: 'Arbejdsområde', icon: 'Folder', group: 'Arbejde' },
  { id: 'opgaver', label: 'Opgaver', icon: 'ListChecks', group: 'Arbejde' },
  { id: 'rutiner', label: 'Rutiner', icon: 'Repeat2', group: 'Arbejde' },
  { id: 'agentPool', label: 'Agent', icon: 'Users', group: 'Arbejde', ownerOnly: true },
  // «Notifikationer» (25/10-2026) er HISTORIKKEN — hele listen, søgbar og
  // pagineret. Den er ikke det samme som `notifications`-aliaset nedenfor,
  // der peger på indstillings-sektionen i SettingsModal hvor man vælger kanal
  // pr. slags. Normaliseringen må ikke slå dem sammen.
  { id: 'notifikationer', label: 'Notifikationer', icon: 'Bell', group: 'Arbejde' },
  { id: 'capacity', label: 'Modeller og kapacitet', icon: 'Gauge', group: 'System', ownerOnly: true },
  { id: 'system', label: 'Systemstatus', icon: 'Cpu', group: 'System', ownerOnly: true },
]

const ALIAS: Partial<Record<Zone, Zone>> = {
  marketplace: 'integrations', connections: 'integrations',
  cheapLane: 'capacity', providers: 'capacity',
  konto: 'account', privacy: 'account', settings: 'general',
  notifications: 'general', appearance: 'general', sprog: 'general', location: 'general',
  memory: 'jarvis', presence: 'jarvis',
  central: 'system', jarvisMind: 'system',
}

export function normalizeZone(zone: Zone): Zone {
  return ALIAS[zone] ?? zone
}

type Listener = (zone: Zone) => void
let listeners: Listener[] = []
let currentZone: Zone = 'mc'

export function getCurrentZone(): Zone { return currentZone }

export function emitZone(zone: Zone): void {
  if (isSettingsZone(zone)) {
    openSettingsModal(zone)
    return
  }
  currentZone = zone
  for (const l of listeners) {
    try { l(zone) } catch { /* en lytter må ikke vælte de andre */ }
  }
}

export function onZone(listener: Listener): () => void {
  listeners.push(listener)
  return () => { listeners = listeners.filter((l) => l !== listener) }
}
