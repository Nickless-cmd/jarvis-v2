/**
 * Selvstændig Indstillinger-modal — kategorier, legacy-mapping og åbnings-bus.
 *
 * Beslutning (Bjørn 06/12-2026): Desk adskiller arbejdsflade (Arbejde / Cowork)
 * fra bruger- og systemindstillinger. Indstillinger åbnes som én modal oven på
 * den aktuelle flade (Chat, Code eller Arbejde) uden at skifte flade.
 *
 * Gamle zone-navne fra `open_ui_panel`, `emitZone` og kommandosøgning mappes
 * her til den tilsvarende kategori og evt. undersektion, så ingen eksisterende
 * kontrakt brydes.
 */

export type SettingsCategory =
  | 'general'
  | 'account'
  | 'jarvis'
  | 'integrations'
  | 'runtime'
  | 'about'

export interface SettingsCategoryDef {
  id: SettingsCategory
  label: string
  icon: string
  ownerOnly?: boolean
}

export const SETTINGS_CATEGORIES: ReadonlyArray<SettingsCategoryDef> = [
  { id: 'general', label: 'Generelt', icon: 'Settings' },
  { id: 'account', label: 'Konto og sikkerhed', icon: 'ShieldCheck' },
  { id: 'jarvis', label: 'Jarvis og hukommelse', icon: 'Brain' },
  { id: 'integrations', label: 'Værktøjer og forbindelser', icon: 'Blocks' },
  { id: 'runtime', label: 'Runtime og hooks', icon: 'SlidersHorizontal', ownerOnly: true },
  { id: 'about', label: 'Forbindelse og om', icon: 'Info' },
]

export interface SettingsOpenTarget {
  category: SettingsCategory
  focusSection?: string
}

const TARGET_MAP: Record<string, SettingsOpenTarget> = {
  settings: { category: 'general' },
  general: { category: 'general' },
  appearance: { category: 'general', focusSection: 'appearance' },
  sprog: { category: 'general', focusSection: 'sprog' },
  notifications: { category: 'general', focusSection: 'notifications' },
  location: { category: 'general', focusSection: 'location' },
  account: { category: 'account' },
  konto: { category: 'account', focusSection: 'konto' },
  privacy: { category: 'account', focusSection: 'privacy' },
  jarvis: { category: 'jarvis' },
  memory: { category: 'jarvis', focusSection: 'memory' },
  presence: { category: 'jarvis', focusSection: 'presence' },
  integrations: { category: 'integrations' },
  marketplace: { category: 'integrations', focusSection: 'marketplace' },
  connections: { category: 'integrations', focusSection: 'connections' },
  runtime: { category: 'runtime' },
  toolHooks: { category: 'runtime', focusSection: 'toolHooks' },
  hooks: { category: 'runtime', focusSection: 'toolHooks' },
  about: { category: 'about' },
  connection: { category: 'about', focusSection: 'connection' },
}

/** Mapper et kategori-id eller legacy zone-navn til et settings-modal-mål.
 *  Returnerer `null` for arbejdsflade-zoner (mc, opgaver, capacity, system …). */
export function resolveSettingsZone(zone: string | undefined | null): SettingsOpenTarget | null {
  const key = (zone || '').trim()
  if (!key) return null
  return TARGET_MAP[key] ?? null
}

/** Returnerer true hvis zonen hører hjemme i den selvstændige indstillingsmodal. */
export function isSettingsZone(zone: string | undefined | null): boolean {
  return resolveSettingsZone(zone) !== null
}

type SettingsListener = (target: SettingsOpenTarget) => void
let listeners: SettingsListener[] = []

/** Åbner den selvstændige Indstillinger-modal oven på den aktuelle flade. */
export function openSettingsModal(target?: string | SettingsOpenTarget): void {
  const resolved: SettingsOpenTarget =
    typeof target === 'object' && target !== null
      ? target
      : resolveSettingsZone(target) ?? { category: 'general' }
  for (const listener of listeners) {
    try { listener(resolved) } catch { /* én lytter må ikke vælte de andre */ }
  }
}

export function onOpenSettingsModal(listener: SettingsListener): () => void {
  listeners.push(listener)
  return () => { listeners = listeners.filter((l) => l !== listener) }
}
