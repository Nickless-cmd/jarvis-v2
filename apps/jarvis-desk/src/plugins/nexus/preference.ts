/** Only an opt-in bit is persisted, scoped to the host's verified account and server. */
export function nexusPreferenceKey(server: string | undefined, userId: string): string {
  if (!server || !userId) return ''
  return 'jarvis:nexus:enabled:v1:' + encodeURIComponent(JSON.stringify([server.replace(/\/+$/, ''), userId]))
}
export function readNexusPreference(key: string): boolean {
  if (!key) return false
  try { return localStorage.getItem(key) === '1' } catch { return false }
}
export function writeNexusPreference(key: string, enabled: boolean): boolean {
  if (!key) return false
  try {
    if (enabled) localStorage.setItem(key, '1')
    else localStorage.removeItem(key)
    return true
  } catch { return false }
}
