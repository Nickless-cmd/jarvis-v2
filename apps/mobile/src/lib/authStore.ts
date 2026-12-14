import * as SecureStore from 'expo-secure-store'
import { DEFAULT_API_BASE_URL, type ApiConfig } from './types'

const KEY = 'jarvis.mobile.auth'

export function normalizeApiBaseUrl(value: string): string {
  const trimmed = value.trim() || DEFAULT_API_BASE_URL
  return trimmed.endsWith('/') ? trimmed : `${trimmed}/`
}

export async function loadAuthConfig(): Promise<ApiConfig | null> {
  const raw = await SecureStore.getItemAsync(KEY)
  if (!raw) return null

  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return null
  }

  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return null
  }

  const { apiBaseUrl, authToken, localUserId } = parsed as Partial<ApiConfig>
  if (typeof authToken !== 'string' || typeof apiBaseUrl !== 'string') {
    return null
  }

  const trimmedToken = authToken.trim()
  if (!trimmedToken) {
    return null
  }

  return {
    apiBaseUrl: normalizeApiBaseUrl(apiBaseUrl),
    authToken: trimmedToken,
    ...(typeof localUserId === 'string' && localUserId ? { localUserId } : {})
  }
}

export async function saveAuthConfig(config: ApiConfig): Promise<void> {
  const normalized: ApiConfig = {
    apiBaseUrl: normalizeApiBaseUrl(config.apiBaseUrl),
    authToken: config.authToken.trim(),
    ...(config.localUserId ? { localUserId: config.localUserId } : {})
  }

  if (!normalized.authToken) {
    throw new Error('authToken required')
  }

  await SecureStore.setItemAsync(KEY, JSON.stringify(normalized))
}

export async function clearAuthConfig(): Promise<void> {
  await SecureStore.deleteItemAsync(KEY)
}
