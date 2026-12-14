/**
 * Workspace-tillid fra klienten (5/12-2026).
 *
 * Reglen bor i `core/services/workspace_trust.py` og eksponeres på
 * `/chat/workspace-trust`. Her er kun de tre kald, så miljø-menuen og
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

/**
 * De mapper brugeren har givet code mode adgang til.
 *
 * `GET /chat/workspace-trust/list` har fandtes siden ruten blev udskilt
 * (3/10-2026) — den er den autoritative liste over HVAD der er givet adgang
 * til. Menuen viste tidligere kun browserens lokale historik, så en mappe
 * der var betroet på en anden enhed var usynlig her.
 *
 * Returnerer `null` ved fejl, så fladen kan sige «kunne ikke hentes» i
 * stedet for at påstå at listen er tom.
 */
export async function hentTrustedFolders(
  config: ApiConfig | undefined,
  kind: string,
): Promise<string[] | null> {
  if (!config) return null
  try {
    const j = await apiFetch<{ folders?: unknown }>(
      config,
      `/chat/workspace-trust/list?kind=${encodeURIComponent(kind)}`,
    )
    const liste = Array.isArray(j?.folders) ? j.folders : []
    // Serveren svarer `[{kind, root, trusted_at}]` — ikke rene strenge. Uden
    // dette blev hver række til "[object Object]" i menuen (målt 5/12-2026).
    return liste
      .map((x) => {
        if (typeof x === 'string') return x
        if (x && typeof x === 'object' && 'root' in x) return String((x as { root?: unknown }).root ?? '')
        return ''
      })
      .filter(Boolean)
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
