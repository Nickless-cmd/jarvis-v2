import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { AppState } from 'react-native'
import { clearAuthConfig, loadAuthConfig, normalizeApiBaseUrl, saveAuthConfig } from '../lib/authStore'
import { stopAllLiveSubscriptions } from '../lib/liveSubscriptions'
import { purgeNativePastes } from '../lib/nativePasteDisk'
import { rydBeskyttedeMedier } from '../lib/protectedMediaCache'
import { fornyOmNoedvendigt } from '../lib/tokenRenewal'
import { activateProtectedScope, beginProtectedScope } from '../lib/protectedScope'
import { _nulstilMermaidCache } from '../lib/mermaid'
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
  const authGeneration = useRef(0)
  const storageChain = useRef<Promise<void>>(Promise.resolve())
  const cleanupChain = useRef<Promise<void>>(Promise.resolve())
  function trackCleanup(action: Promise<void>): Promise<void> {
    cleanupChain.current = Promise.all([cleanupChain.current, action]).then(() => undefined)
    return cleanupChain.current
  }
  function withStorage<T>(action: () => Promise<T>): Promise<T> {
    const result = storageChain.current.then(action)
    storageChain.current = result.then(() => undefined, () => undefined)
    return result
  }

  useEffect(() => {
    // Forny tokenet ved opstart. Mikkels telefon hamrede 927 gange på seks
    // timer med et udløbet token og havde ingen vej tilbage; nu har den én.
    // fornyOmNoedvendigt rører kun serveren når det faktisk trænger, og
    // returnerer den gamle config uændret hvis noget går galt.
    const generation = authGeneration.current
    loadAuthConfig()
      .then((c) => (c && generation === authGeneration.current ? fornyOmNoedvendigt(c, (next) => withStorage(async () => {
        if (generation !== authGeneration.current) throw new Error('Sessionen er ændret')
        await saveAuthConfig(next)
      })) : null))
      .then(async (c) => {
        if (c && !c.localUserId && generation === authGeneration.current) {
          try {
            c = { ...c, localUserId: await validateAuthToken(c) }
            await withStorage(async () => {
              if (generation !== authGeneration.current) throw new Error('Sessionen er ændret')
              await saveAuthConfig(c!)
            })
          }
          catch { /* Offline legacy login remains usable; encrypted pastes stay unavailable. */ }
        }
        if (c && generation === authGeneration.current) {
          try {
            const ticket = await beginProtectedScope()
            if (generation === authGeneration.current) await activateProtectedScope(ticket, c)
          } catch { console.warn('Beskyttede filer er ikke tilgængelige') }
        }
        if (generation === authGeneration.current) setConfig(c)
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
      const generation = authGeneration.current
      void fornyOmNoedvendigt(config, async (next) => {
        await trackCleanup(rydBeskyttedeMedier())
        if (!active || generation !== authGeneration.current) throw new Error('Sessionen er ændret')
        const ticket = await beginProtectedScope()
        await withStorage(async () => {
          if (!active || generation !== authGeneration.current) throw new Error('Sessionen er ændret')
          await saveAuthConfig(next)
        })
        if (!active || generation !== authGeneration.current) throw new Error('Sessionen er ændret')
        try { await activateProtectedScope(ticket, next) }
        catch { console.warn('Beskyttede filer er ikke tilgængelige') }
      }).then((next) => {
        if (active && generation === authGeneration.current && next.authToken !== config.authToken) setConfig(next)
      })
    })
    return () => { active = false; sub.remove() }
  }, [config])

  const value = useMemo<AuthContextValue>(
    () => ({
      config,
      loading,
      signInWithToken: async (apiBaseUrl, authToken) => {
        _nulstilMermaidCache()
        const generation = ++authGeneration.current
        const ensureCurrent = () => { if (generation !== authGeneration.current) throw new Error('Sessionen er ændret') }
        const next: ApiConfig = {
          apiBaseUrl: normalizeApiBaseUrl(apiBaseUrl || DEFAULT_API_BASE_URL),
          authToken: authToken.trim()
        }

        next.localUserId = await validateAuthToken(next)
        ensureCurrent()
        await cleanupChain.current
        ensureCurrent()
        if (config && (config.apiBaseUrl !== next.apiBaseUrl || config.localUserId !== next.localUserId || config.authToken !== next.authToken)) {
          // Bruger-/server-skift: ingen abonnement maa overleve den forrige session.
          if (config.apiBaseUrl !== next.apiBaseUrl || config.localUserId !== next.localUserId) stopAllLiveSubscriptions()
          await trackCleanup((async () => {
            await rydBeskyttedeMedier()
            if (config.apiBaseUrl !== next.apiBaseUrl || config.localUserId !== next.localUserId) await purgeNativePastes(config)
          })())
        }
        ensureCurrent()
        const ticket = await beginProtectedScope()
        ensureCurrent()
        await withStorage(async () => { ensureCurrent(); await saveAuthConfig(next) })
        ensureCurrent()
        const saved = await loadAuthConfig()
        ensureCurrent()
        try { await activateProtectedScope(ticket, next) }
        catch { console.warn('Beskyttede filer er ikke tilgængelige') }
        ensureCurrent()
        setConfig(saved)
      },
      signOut: async () => {
        // Central logout-hook (acceptraekke 49): stop alle live-abonnementer foerst.
        stopAllLiveSubscriptions()
        _nulstilMermaidCache()
        const generation = ++authGeneration.current
        setConfig(null)
        // Reserve storage order immediately, even when native cleanup is slow.
        const clearing = withStorage(clearAuthConfig).then(() => ({ ok: true as const }), (error: unknown) => ({ ok: false as const, error }))
        const mediaCleanup = trackCleanup((async () => { await rydBeskyttedeMedier(); if (config) await purgeNativePastes(config) })())
        try { await mediaCleanup }
        finally {
          const result = await clearing
          if (generation === authGeneration.current) setConfig(null)
          if (!result.ok) throw result.error
        }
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
