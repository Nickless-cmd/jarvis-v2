/** Native config changes used by login recovery. No IO in these decisions. */
export interface AuthConfig {
  apiBaseUrl: string
  authToken: string | null
}

export function mayMigrateLegacyToken(parsed: Partial<AuthConfig>): boolean {
  // An explicit null is a durable logout, not a missing value.
  return !Object.prototype.hasOwnProperty.call(parsed, 'authToken')
}

export function mergeNativeConfig<T extends AuthConfig>(current: T, patch: Partial<T>): T {
  const provided = Object.fromEntries(
    Object.entries(patch).filter(([, value]) => value !== undefined),
  ) as Partial<T>
  return { ...current, ...provided }
}

export function clearRejectedNativeAuth<T extends AuthConfig>(
  current: T, rejected: AuthConfig,
): T | null {
  if (!rejected.authToken || current.apiBaseUrl !== rejected.apiBaseUrl ||
      current.authToken !== rejected.authToken) return null
  return { ...current, authToken: null }
}
