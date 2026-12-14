import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { AppState } from 'react-native'
import { clearAuthConfig, loadAuthConfig, normalizeApiBaseUrl, saveAuthConfig } from '../lib/authStore'
import { purgeNativePastes } from '../lib/nativePasteDisk'
import { fornyOmNoedvendigt } from '../lib/tokenRenewal'
import { DEFAULT_API_BASE_URL, type ApiConfig } from '../lib/types'

interface AuthContextValue {
  config: ApiConfig | null
  loading: boolean
  signInWithToken: (apiBaseUrl: string, authToken: string) => Promise<void>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

async function validateAuthToken(config: ApiConfig): Promise<string> {
  let response: Response

  try {
    response = await fetch(`${config.apiBaseUrl}api/whoami`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${config.authToken}`
      }
    })
  } catch {
    throw new Error('Kunne ikke kontakte Jarvis API for at validere token')
  }

  if (!response.ok) {
    throw new Error('Token blev afvist af Jarvis API')
  }
  const identity = await response.json()
  const id = identity.canonical_user_id || identity.user_id
  if (typeof id !== 'string' || !id) throw new Error('Serverens kontoidentitet mangler')
  return id
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<ApiConfig | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Forny tokenet ved opstart. Mikkels telefon hamrede 927 gange på seks
    // timer med et udløbet token og havde ingen vej tilbage; nu har den én.
    // fornyOmNoedvendigt rører kun serveren når det faktisk trænger, og
    // returnerer den gamle config uændret hvis noget går galt.
    loadAuthConfig()
      .then((c) => (c ? fornyOmNoedvendigt(c, saveAuthConfig) : null))
      .then(async (c) => {
        if (c && !c.localUserId) {
          try { c = { ...c, localUserId: await validateAuthToken(c) }; await saveAuthConfig(c) }
          catch { /* Offline legacy login remains usable; encrypted pastes stay unavailable. */ }
        }
        setConfig(c)
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    // Og igen når appen kommer i forgrunden. Android holder appen i live i
    // dagevis, så opstart alene ville aldrig køre igen på en telefon der bare
    // bliver skiftet væk fra og tilbage til.
    let active = true
    const sub = AppState.addEventListener('change', (s) => {
      if (s !== 'active' || !config) return
      void fornyOmNoedvendigt(config, saveAuthConfig).then((next) => {
        if (active && next.authToken !== config.authToken) setConfig(next)
      })
    })
    return () => { active = false; sub.remove() }
  }, [config])

  const value = useMemo<AuthContextValue>(
    () => ({
      config,
      loading,
      signInWithToken: async (apiBaseUrl, authToken) => {
        const next: ApiConfig = {
          apiBaseUrl: normalizeApiBaseUrl(apiBaseUrl || DEFAULT_API_BASE_URL),
          authToken: authToken.trim()
        }

        next.localUserId = await validateAuthToken(next)
        if (config && (config.apiBaseUrl !== next.apiBaseUrl || config.localUserId !== next.localUserId)) await purgeNativePastes(config)
        await saveAuthConfig(next)
        setConfig(await loadAuthConfig())
      },
      signOut: async () => {
        setConfig(null)
        try { if (config) await purgeNativePastes(config) }
        finally { await clearAuthConfig(); setConfig(null) }
      }
    }),
    [config, loading]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider')
  }

  return ctx
}

/**
 * Auth UDEN krav om en provider.
 *
 * `useAuth` kaster hvis den bruges uden for træet, og det er rigtigt for alt
 * der ikke kan fungere uden en konto. Men en besked-boble KAN: den bruger kun
 * config til at læse op med Jarvis' stemme, og uden den falder den tilbage på
 * telefonens. At kaste dér ville gøre komponenten umulig at rendere alene —
 * i en test, i en fejlskærm, i et fremtidigt preview.
 */
export function useAuthOptional(): { config: ApiConfig | null } {
  const ctx = useContext(AuthContext)
  return { config: ctx?.config ?? null }
}
