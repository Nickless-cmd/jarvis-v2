/**
 * Hvem ejer et lokalt paste-lager, og må det skrive varigt?
 *
 * `scope` = server-origin + kanonisk bruger-id. To konti — eller to servere — deler aldrig
 * et lager, og mangler en af delene, er scope tomt, og lageret fejler LUKKET (se
 * `localPasteStore`). Registret sikrer at Composer og de afsendte beskeders chips taler med
 * SAMME instans: i hukommelses-tilstand (medlem på web) findes den lokale tekst kun dér.
 */
import { createLocalPasteStore, purgeAllLocalPastes, type LocalPasteStore } from './localPasteStore'

export function pasteScopeFor(apiBaseUrl: string | undefined, userId: string | undefined): string {
  const user = (userId ?? '').trim()
  const origin = (apiBaseUrl ?? '').trim().replace(/\/+$/, '')
  return user && origin ? `${origin}|${user}` : ''
}

/**
 * Må store pastes gemmes VARIGT på denne maskine? Samme regel som kladde-tekst
 * (`persistPrivateText` i Composer): ejeren, eller Electron-appen. Et medlem på web/PWA
 * persisterer ikke privat tekst ukrypteret — der findes ingen klient-nøgle at kryptere med —
 * så deres paste bliver i hukommelsen og siger det.
 */
export function pastePersistAllowed(role: string | undefined, isDesktopApp: boolean): boolean {
  return role === 'owner' || isDesktopApp
}

const registry = new Map<string, LocalPasteStore>()

export function getLocalPasteStore(scope: string, persist: boolean): LocalPasteStore {
  const key = `${persist ? 'p' : 'm'}|${scope}`
  let s = registry.get(key)
  if (!s) {
    s = createLocalPasteStore({ scope, persist })
    registry.set(key, s)
    // Bounded oprydning ved første brug i denne session: afsendte, synkroniserede pastes ældre end
    // retentionen / over budgettet ryddes; usendte kladder rører den aldrig. Uden et kaldested ville
    // `cleanup()` aldrig køre i drift.
    if (persist && scope) {
      const store = s
      queueMicrotask(() => { void store.cleanup().catch(() => undefined) })
    }
  }
  return s
}

/** Glem alle instanser (tests, kontoskifte). Rører ikke IndexedDB. */
export function resetPasteStores(): void {
  registry.clear()
}

/** Log ud / fuld sletning: ryd varigt lager for ALLE konti og glem instanserne. */
export async function purgeLocalPastes(): Promise<void> {
  registry.clear()
  await purgeAllLocalPastes()
}
