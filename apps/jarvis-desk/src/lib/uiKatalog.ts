/** UI-katalogversion denne klient forstår (serverens `ui_catalog_version.SUPPORTED`). */
export const UI_CATALOG_VERSION = 1

/** Handshake-header: annoncerer hvilken katalogversion klienten kan rendere. */
export const UI_CATALOG_HEADER = 'X-Jarvis-UI-Catalog'

/** Kendt version? Fraværende version = ældre server uden felt = kendt. */
export function erKendtKatalogVersion(raw: unknown): boolean {
  if (raw === undefined || raw === null) return true
  return typeof raw === 'number' && Number.isInteger(raw) && raw === UI_CATALOG_VERSION
}
