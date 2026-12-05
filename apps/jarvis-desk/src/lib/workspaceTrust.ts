/**
 * Workspace-tillid fra klienten (5/12-2026).
 *
 * Reglen bor i `core/services/workspace_trust.py` og eksponeres på
 * `/chat/workspace-trust`. Her er kun de to kald, så miljø-menuen og
 * sti-udfoldningen i panelet deler ÉN implementering i stedet for at have
 * hver sin kopi af samme regel.
 */
import { apiFetch, type ApiConfig } from './api'

/** Er mappen betroet? `null` betyder «kunne ikke afgøres» — ikke «nej». */
export async function hentFolderTrust(
  config: ApiConfig | undefined,
  kind: string,
  root: string,
): Promise<boolean | null> {
  if (!config || !root) return null
  try {
    const j = await apiFetch<{ trusted?: boolean }>(
      config,
      `/chat/workspace-trust?kind=${encodeURIComponent(kind)}&root=${encodeURIComponent(root)}`,
    )
    return Boolean(j?.trusted)
  } catch {
    return null
  }
}

/** Sæt eller fjern tillid. Returnerer den nye tilstand, eller null ved fejl. */
export async function saetFolderTrust(
  config: ApiConfig | undefined,
  kind: string,
  root: string,
  trusted: boolean,
): Promise<boolean | null> {
  if (!config || !root) return null
  try {
    const j = await apiFetch<{ trusted?: boolean }>(config, '/chat/workspace-trust', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, root, trusted }),
    })
    return Boolean(j?.trusted)
  } catch {
    return null
  }
}
