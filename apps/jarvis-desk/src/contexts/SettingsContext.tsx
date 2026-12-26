import { createContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { fornyOmNoedvendigt } from '../lib/tokenRenewal'
import { whoami, type WhoAmI } from '../lib/api'
import { purgeLocalPastes } from '../lib/pasteScope'
import { StreamError } from '../lib/streamClient'
import { clearBrowserConfig, readBrowserConfig, writeBrowserConfig } from '../lib/browserConfig'
import { stopAllLiveSubscriptions } from '../lib/liveSubscriptions'
import { onUnauthorized } from '../lib/authEvents'
import { clearPrivateComposerStorage } from '../lib/composerPrefs'

export interface AppSettings {
  apiBaseUrl: string
  authToken: string | null
  appId?: string
  theme: 'dark'
  defaultModel: string
  defaultThinking: 'think' | 'fast'
  trustDefault: 'ask' | 'trust'
}

export interface SettingsContextValue {
  settings: AppSettings | null
  auth: WhoAmI | null
  isConfigured: boolean
  authStatus?: 'checking' | 'ready' | 'offline' | 'idle'
  update: (partial: Partial<AppSettings>) => Promise<void>
}

const DEFAULTS: Omit<AppSettings, 'apiBaseUrl' | 'authToken'> = {
  theme: 'dark',
  defaultModel: 'deepseek-v4-flash',
  defaultThinking: 'think',
  trustDefault: 'ask',
}

interface DeskBridge {
  config: {
    get: () => Promise<{ apiBaseUrl: string; authToken: string | null; appId?: string }>
    set: (cfg: { apiBaseUrl: string; authToken: string | null }) => Promise<boolean>
    clearRejectedAuth: (cfg: { apiBaseUrl: string; authToken: string }) => Promise<boolean>
  }
}

function deskBridge(): DeskBridge | undefined {
  return (window as unknown as { jarvisDesk?: DeskBridge }).jarvisDesk
}

export const SettingsContext = createContext<SettingsContextValue | null>(null)

export function SettingsProvider({
  children,
  initialConfig,
}: {
  children: ReactNode
  initialConfig?: { apiBaseUrl: string; authToken: string | null }
}) {
  const [settings, setSettings] = useState<AppSettings | null>(
    initialConfig ? { ...DEFAULTS, ...initialConfig } : null,
  )
  const settingsRef = useRef(settings)
  const [auth, setAuth] = useState<WhoAmI | null>(null)
  const browser = !initialConfig && !deskBridge()
  const [authStatus, setAuthStatus] = useState<'checking' | 'ready' | 'offline' | 'idle'>(
    'checking',
  )

  // Load fra Electron-config ved rigtig opstart (ingen initialConfig).
  useEffect(() => {
    if (initialConfig) return
    const w = deskBridge()
    if (!w) {
      const loaded = { ...DEFAULTS, ...readBrowserConfig() }
      settingsRef.current = loaded
      setSettings(loaded)
      return
    }
    w.config
      .get()
      .then((cfg) => {
        const loaded = { ...DEFAULTS, ...cfg }
        settingsRef.current = loaded
        setSettings(loaded)
      })
      .catch(() => {
        const empty = { ...DEFAULTS, apiBaseUrl: '', authToken: null }
        settingsRef.current = empty
        setSettings(empty)
      })
  }, [initialConfig])

  const isConfigured = !!(settings?.apiBaseUrl && settings?.authToken)

  useEffect(() => {
    if (!browser) return
    return onUnauthorized((rejected) => {
      const current = settingsRef.current
      if (current?.apiBaseUrl !== rejected.apiBaseUrl ||
          current?.authToken !== rejected.authToken) return
      stopAllLiveSubscriptions()
      void purgeLocalPastes()
      clearBrowserConfig()
      setAuth(null)
      setAuthStatus('idle')
      if (current) {
        const cleared = { ...current, authToken: null }
        settingsRef.current = cleared
        setSettings(cleared)
      }
    })
  }, [browser])

  // Cache-first whoami: ved offline-boot beholdes sidste-kendte rolle (ingen
  // overskrivning ved fejl).
  useEffect(() => {
    if (!isConfigured || !settings) return
    let alive = true
    const checked = { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }
    const currentSession = () => alive && settingsRef.current?.apiBaseUrl === checked.apiBaseUrl
      && settingsRef.current?.authToken === checked.authToken
    setAuthStatus('checking')
    whoami(checked)
      .then((identity) => {
        if (!currentSession()) return
        if (browser && identity.role !== 'owner') clearPrivateComposerStorage()
        setAuth(identity)
        setAuthStatus('ready')
      })
      .catch((err: unknown) => {
        if (!currentSession()) return
        if (err instanceof StreamError && err.statusCode === 401) {
          stopAllLiveSubscriptions()
          if (browser) clearBrowserConfig()
          else if (checked.authToken) {
            // Main process compares the rejected credentials before writing.
            // A late 401 cannot erase a newer native login.
            void deskBridge()?.config.clearRejectedAuth({
              apiBaseUrl: checked.apiBaseUrl, authToken: checked.authToken,
            }).catch(() => {
              // Renderer stays on SetupScreen; never restore a rejected token.
              console.warn('Desk could not persist rejected login removal')
            })
          }
          void purgeLocalPastes()
          const cleared = { ...settingsRef.current!, authToken: null }
          settingsRef.current = cleared
          setSettings(cleared)
          setAuth(null)
          setAuthStatus('idle')
        } else {
          setAuthStatus('offline')
        }
      })
    return () => { alive = false }
  }, [browser, isConfigured, settings?.apiBaseUrl, settings?.authToken])

  const update = async (partial: Partial<AppSettings>) => {
    const current = settingsRef.current
    const next = current ? { ...current, ...partial } : { ...DEFAULTS, ...readBrowserConfig(), ...partial }
    // Central logout-hook (acceptraekke 49): logout (token ryddet) eller skift af
    // server stopper ALLE live-abonnementer foer state aendres. Token-fornyelse
    // (nyt token, samme bruger) beroeres ikke.
    if (current && (('authToken' in partial && !partial.authToken && current.authToken)
      || (partial.apiBaseUrl !== undefined && partial.apiBaseUrl !== current.apiBaseUrl))) {
      stopAllLiveSubscriptions()
    }
    settingsRef.current = next
    setSettings(next)
    // Log ud (tokenet ryddes): lokalt paste-indhold hører til den bruger der var logget ind og
    // må ikke efterlades på en delt maskine. Rydder varigt lager for ALLE konti.
    if ('authToken' in partial && !partial.authToken && current?.authToken) void purgeLocalPastes()
    if (next.authToken !== current?.authToken || next.apiBaseUrl !== current?.apiBaseUrl) {
      setAuth(null)
      setAuthStatus(next.authToken ? 'checking' : 'idle')
    }
    if (browser) {
      writeBrowserConfig(next)
      // Kun et SKIFT i tokenet kraever en ny login-kontrol. `fornyOmNoedvendigt`
      // kalder `update` med det token serveren svarede — og svarer serveren det
      // SAMME token, er der intet nyt at tjekke. Satte vi `checking` alligevel,
      // stod fladen fast: whoami-effekten fyrer kun naar `authToken` aendrer
      // sig, saa «Kontrollerer login…» blev aldrig afloest af «ready».
      // Maalt 9/11-2026: det var praecis hvad der skete i syntesten.
      // The state change above applies to both PWA and Electron.
    }
    const w = deskBridge()
    if (w && current) {
      await w.config.set({
        apiBaseUrl: next.apiBaseUrl,
        authToken: next.authToken,
      })
    }
  }

  // Forny tokenet i god tid. Tokens har fast udløb, og indtil nu var eneste
  // kur at minte et nyt i hånden — det var dét der låste Mikkels telefon ude
  // (927 × 401 paa seks timer med grunden `token expired`).
  //
  // fornyOmNoedvendigt rører kun serveren når der er under en tredjedel af
  // levetiden tilbage, og returnerer den gamle config uændret hvis noget går
  // galt. Derfor er der ingen fejlsti at håndtere her.
  useEffect(() => {
    if (!settings?.authToken || !settings.apiBaseUrl) return
    void fornyOmNoedvendigt(
      { apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken },
      async (c) => {
        if (settingsRef.current?.apiBaseUrl === settings.apiBaseUrl &&
            settingsRef.current?.authToken === settings.authToken) {
          await update({ authToken: c.authToken })
        }
      },
    )
    // `update` udelades bevidst: den gendannes hver render og ville gøre
    // effekten til en løkke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings?.apiBaseUrl, settings?.authToken])

  const value = useMemo<SettingsContextValue>(
    () => ({ settings, auth, isConfigured, authStatus, update }),
    [settings, auth, isConfigured, authStatus, browser],
  )
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}
