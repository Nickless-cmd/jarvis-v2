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
    get: () => Promise<{ apiBaseUrl: string; authToken: string | null }>
    set: (cfg: { apiBaseUrl: string; authToken: string | null }) => Promise<boolean>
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
  const [auth, setAuth] = useState<WhoAmI | null>(null)
  const lastUserIdRef = useRef<string | null>(null)
  const browser = !initialConfig && !deskBridge()
  const [authStatus, setAuthStatus] = useState<'checking' | 'ready' | 'offline' | 'idle'>(
    browser ? 'checking' : 'ready',
  )

  // Load fra Electron-config ved rigtig opstart (ingen initialConfig).
  useEffect(() => {
    if (initialConfig) return
    const w = deskBridge()
    if (!w) {
      setSettings({ ...DEFAULTS, ...readBrowserConfig() })
      return
    }
    w.config
      .get()
      .then((cfg) => setSettings({ ...DEFAULTS, ...cfg }))
      .catch(() => setSettings({ ...DEFAULTS, apiBaseUrl: '', authToken: null }))
  }, [initialConfig])

  const isConfigured = !!(settings?.apiBaseUrl && settings?.authToken)

  useEffect(() => {
    if (!browser) return
    return onUnauthorized(() => {
      lastUserIdRef.current = null
      stopAllLiveSubscriptions()
      clearBrowserConfig()
      setAuth(null)
      setAuthStatus('idle')
      setSettings((s) => s ? { ...s, authToken: null } : s)
    })
  }, [browser])

  // Cache-first whoami: ved offline-boot beholdes sidste-kendte rolle (ingen
  // overskrivning ved fejl).
  useEffect(() => {
    if (!isConfigured || !settings) return
    let alive = true
    if (browser) setAuthStatus('checking')
    whoami({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken })
      .then((identity) => {
        if (!alive) return
        if (lastUserIdRef.current && identity.user_id && identity.user_id !== lastUserIdRef.current) {
          stopAllLiveSubscriptions()
        }
        lastUserIdRef.current = identity.user_id || null
        if (browser && identity.role !== 'owner') clearPrivateComposerStorage()
        setAuth(identity)
        if (browser) setAuthStatus('ready')
      })
      .catch((err: unknown) => {
        if (!alive) return
        const unauthorized = err instanceof StreamError && err.statusCode === 401
        // 401 ugyldiggoer den sporede bruger i ALLE flader (ogsaa Electron), saa
        // et senere login ikke fejlagtigt faar et bruger-skift ud af et gammelt id.
        if (unauthorized) lastUserIdRef.current = null
        if (!browser) return
        if (unauthorized) {
          stopAllLiveSubscriptions()
          clearBrowserConfig()
          setSettings((s) => s ? { ...s, authToken: null } : s)
          setAuthStatus('idle')
        } else {
          setAuthStatus('offline')
        }
      })
    return () => { alive = false }
  }, [browser, isConfigured, settings?.apiBaseUrl, settings?.authToken])

  const update = async (partial: Partial<AppSettings>) => {
    const next = settings ? { ...settings, ...partial } : { ...DEFAULTS, ...readBrowserConfig(), ...partial }
    // Central logout-hook (acceptraekke 49): logout (token ryddet) eller skift af
    // server stopper ALLE live-abonnementer foer state aendres. Token-fornyelse
    // (nyt token, samme bruger) beroeres ikke.
    if (settings && (('authToken' in partial && !partial.authToken && settings.authToken)
      || (partial.apiBaseUrl !== undefined && partial.apiBaseUrl !== settings.apiBaseUrl))) {
      lastUserIdRef.current = null
      stopAllLiveSubscriptions()
    }
    setSettings(next)
    // Log ud (tokenet ryddes): lokalt paste-indhold hører til den bruger der var logget ind og
    // må ikke efterlades på en delt maskine. Rydder varigt lager for ALLE konti.
    if ('authToken' in partial && !partial.authToken && settings?.authToken) void purgeLocalPastes()
    if (browser) {
      writeBrowserConfig(next)
      // Kun et SKIFT i tokenet kraever en ny login-kontrol. `fornyOmNoedvendigt`
      // kalder `update` med det token serveren svarede — og svarer serveren det
      // SAMME token, er der intet nyt at tjekke. Satte vi `checking` alligevel,
      // stod fladen fast: whoami-effekten fyrer kun naar `authToken` aendrer
      // sig, saa «Kontrollerer login…» blev aldrig afloest af «ready».
      // Maalt 9/11-2026: det var praecis hvad der skete i syntesten.
      if (next.authToken !== settings?.authToken) {
        setAuth(null)
        setAuthStatus(next.authToken ? 'checking' : 'idle')
      }
    }
    const w = deskBridge()
    if (w && settings) {
      await w.config.set({
        apiBaseUrl: partial.apiBaseUrl ?? settings.apiBaseUrl,
        authToken: partial.authToken !== undefined ? partial.authToken : settings.authToken,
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
      async (c) => { await update({ authToken: c.authToken }) },
    )
    // `update` udelades bevidst: den gendannes hver render og ville gøre
    // effekten til en løkke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings?.apiBaseUrl, settings?.authToken])

  const value = useMemo<SettingsContextValue>(
    () => ({ settings, auth, isConfigured, authStatus: browser ? authStatus : undefined, update }),
    [settings, auth, isConfigured, authStatus, browser],
  )
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}
