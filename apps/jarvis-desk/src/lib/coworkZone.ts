/** Navigation for Arbejde. Old zone names remain accepted because Jarvis,
 * command search and older clients can still open a specific panel. */
export type Zone =
  | 'mc' | 'opgaver' | 'rutiner' | 'agentPool' | 'capacity' | 'integrations' | 'notifikationer'
  | 'general' | 'account' | 'workspace' | 'jarvis' | 'system' | 'about'
  | 'marketplace' | 'cheapLane' | 'providers'
  | 'konto' | 'privacy' | 'notifications' | 'appearance' | 'sprog'
  | 'location' | 'presence' | 'memory' | 'connections'
  | 'central' | 'jarvisMind' | 'settings'

/** Arbejde-fanens punkter følger referencebilledet for Arbejds Mode 2.0:
 *  Mission Control, Arbejdsområde, Opgaver, Rutiner, Agent, Notifikationer —
 *  i den rækkefølge. Hvert punkt peger på en flade der findes: `opgaver` er
 *  `SideOpgavePanel`, `rutiner` er `RoutinesView`, `workspace` er
 *  `WorkspaceSection`. Der er ingen tom skal i listen. */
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
  // der peger på indstillings-sektionen hvor man vælger kanal pr. slags.
  // De to navne ligger tæt på hinanden med vilje: den danske er fladen, den
  // engelske er den gamle indstillings-zone som `open_ui_panel` stadig kan
  // kalde. Normaliseringen nedenfor må ikke slå dem sammen.
  { id: 'notifikationer', label: 'Notifikationer', icon: 'Bell', group: 'Arbejde' },
  { id: 'capacity', label: 'Modeller og kapacitet', icon: 'Gauge', group: 'Ressourcer', ownerOnly: true },
  { id: 'integrations', label: 'Værktøjer og forbindelser', icon: 'Blocks', group: 'Ressourcer' },
  { id: 'general', label: 'Generelt', icon: 'Settings', group: 'Indstillinger' },
  { id: 'account', label: 'Konto og sikkerhed', icon: 'ShieldCheck', group: 'Indstillinger' },
  { id: 'jarvis', label: 'Jarvis og hukommelse', icon: 'Brain', group: 'Indstillinger' },
  { id: 'system', label: 'Systemstatus', icon: 'Cpu', group: 'System', ownerOnly: true },
  { id: 'about', label: 'Om og hjælp', icon: 'Info', group: 'Om' },
]

const ALIAS: Partial<Record<Zone, Zone>> = {
  marketplace: 'integrations', connections: 'integrations',
  cheapLane: 'capacity', providers: 'capacity',
  konto: 'account', privacy: 'account', settings: 'account',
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
  currentZone = zone
  for (const l of listeners) {
    try { l(zone) } catch { /* en lytter må ikke vælte de andre */ }
  }
}

export function onZone(listener: Listener): () => void {
  listeners.push(listener)
  return () => { listeners = listeners.filter((l) => l !== listener) }
}
