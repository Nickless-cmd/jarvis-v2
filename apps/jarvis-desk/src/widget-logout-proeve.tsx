/// <reference types="vite/client" />
/**
 * Browser-harness for acceptrække 49: «logout/switch stops subscriptions».
 *
 * Monterer produktionens `SettingsProvider` (ægte browser-mode via
 * `writeBrowserConfig` + `/auth/whoami`) sammen med produktionens `WidgetBlock`
 * under aktiv værts-`frame-src`-CSP og et valgfrit uafhængigt
 * `streamWidgetLive`-abonnement (ikke bundet til React re-render), så testen
 * i ægte headless Chromium kan måle at den centrale `stopAllLiveSubscriptions()`-
 * hook faktisk aborterer levende SSE-forbindelser ved logout, server-skift,
 * bruger-skift og 401 — uden at røre abonnementet ved token-fornyelse for samme
 * bruger.
 */
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/raekkevisning.css'
import { SettingsProvider } from './contexts/SettingsContext'
import { useSettings } from './hooks/useSettings'
import { WidgetBlock } from './components/rich/WidgetBlock'
import { activeLiveSubscriptionCount } from './lib/liveSubscriptions'
import { streamWidgetLive, type WidgetLiveRamme } from './lib/widgetLive'

const params = new URLSearchParams(location.search)
const initialApi = params.get('api') || ''
const initialToken = params.get('token') || 'row49-user-a-token'
const serverBApi = params.get('apiB') || ''
const renewedToken = params.get('renewedToken') || 'row49-user-a-renewed'
const userBToken = params.get('userBToken') || 'row49-user-b-token'
const attachmentId = params.get('attachment') || 'widget-row49'
const filename = params.get('filename') || 'live-row49.html'
const withWidget = params.get('widget') !== '0'
const withDetached = params.get('detached') !== '0'

function Stage() {
  const { settings, auth, authStatus, isConfigured, update } = useSettings()
  const [detachedFrames, setDetachedFrames] = useState<Array<{ revision: number; label: string }>>([])
  const [detachedStatus, setDetachedStatus] = useState<string>('idle')
  const [activeCount, setActiveCount] = useState<number>(activeLiveSubscriptionCount())

  // Uafhængigt live-abonnement: afhænger IKKE af `settings`, så React aldrig
  // aborterer det ved logout/skift. Kun `stopAllLiveSubscriptions()` kan lukke det.
  useEffect(() => {
    if (!withDetached || !initialApi) return
    const sub = streamWidgetLive(
      { apiBaseUrl: initialApi, authToken: initialToken },
      'agents',
      'detached-49',
      (r: WidgetLiveRamme) => {
        if (r.type === 'heartbeat') return
        const label =
          r.data && typeof r.data === 'object' && 'label' in (r.data as Record<string, unknown>)
            ? String((r.data as Record<string, unknown>).label ?? '')
            : ''
        setDetachedFrames((prev) => [...prev, { revision: r.revision, label }])
      },
      (status) => setDetachedStatus(status),
    )
    return () => sub.abort()
  }, [])

  useEffect(() => {
    const id = window.setInterval(() => {
      setActiveCount(activeLiveSubscriptionCount())
    }, 50)
    return () => window.clearInterval(id)
  }, [])

  return (
    <main id="row49-stage" style={{ maxWidth: 680, margin: '16px auto' }}>
      <div id="auth-status" data-testid="auth-status">{authStatus ?? ''}</div>
      <div id="auth-user" data-testid="auth-user">{auth?.user_id ?? ''}</div>
      <div id="configured" data-testid="configured">{isConfigured ? '1' : '0'}</div>
      <div id="current-api" data-testid="current-api">{settings?.apiBaseUrl ?? ''}</div>
      <div id="active-count" data-testid="active-count">{String(activeCount)}</div>
      <div id="detached-status" data-testid="detached-status">{detachedStatus}</div>
      <pre id="detached-frames" data-testid="detached-frames">{JSON.stringify(detachedFrames)}</pre>

      <div style={{ display: 'flex', gap: 8, margin: '8px 0' }}>
        <button
          type="button"
          data-testid="btn-logout"
          onClick={() => void update({ authToken: null })}
        >
          Log ud
        </button>
        <button
          type="button"
          data-testid="btn-switch-server"
          onClick={() => void update({ apiBaseUrl: serverBApi })}
        >
          Skift server
        </button>
        <button
          type="button"
          data-testid="btn-renew-token"
          onClick={() => void update({ authToken: renewedToken })}
        >
          Forny token
        </button>
        <button
          type="button"
          data-testid="btn-switch-user"
          onClick={() => void update({ authToken: userBToken })}
        >
          Skift bruger
        </button>
      </div>

      {withWidget && settings ? (
        <WidgetBlock
          block={{ attachment_id: attachmentId, filename }}
          config={{ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }}
        />
      ) : null}
    </main>
  )
}

createRoot(document.getElementById('root')!).render(
  <SettingsProvider initialConfig={{ apiBaseUrl: initialApi, authToken: initialToken }}>
    <Stage />
  </SettingsProvider>,
)
document.body.dataset.klar = '1'
