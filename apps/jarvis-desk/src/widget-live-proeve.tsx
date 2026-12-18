/// <reference types="vite/client" />
/**
 * Browser-harness for acceptrække 50: monterer produktionens `WidgetBlock`
 * med aktiv værts-`frame-src`-CSP mod en lokal FastAPI-server i ægte headless
 * Chromium, så hele den levende bro (`fetchBlobWithAuth` -> `widgetBridgeGate`
 * -> `MessageChannel` -> `streamWidgetLive` -> `observeWidgetFreshness` ->
 * sandkassens `_live_js`) måles samlet.
 */
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/raekkevisning.css'
import { WidgetBlock } from './components/rich/WidgetBlock'

const params = new URLSearchParams(location.search)
const apiBaseUrl = params.get('api') || ''
const authToken = params.get('token') || 'row50-test-token'
const attachmentId = params.get('attachment') || 'widget-row50'
const filename = params.get('filename') || 'live-row50.html'

function App() {
  return (
    <main id="widget-live-stage" style={{ maxWidth: 640, margin: '16px auto' }}>
      <WidgetBlock
        block={{ attachment_id: attachmentId, filename }}
        config={{ apiBaseUrl, authToken }}
      />
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
document.body.dataset.klar = '1'
