/// <reference types="vite/client" />
/**
 * Browser-harness e1 (acceptrækkerne 25, 72, 73, 75): hele fladekataloget i Chat- eller Code-tilstand
 * (`?mode=chat|code`) i en RIGTIG Chromium. Samme komponent og samme CSS som produktionen; ingen API.
 * Serveres kun af vite dev-server.
 */
import { createRoot } from 'react-dom/client'
import { useLayoutEffect } from 'react'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import { FladeKontrolContext, NativeRichBlock } from './components/rich/NativeRichBlock'
import { WidgetPrompt } from './components/rich/WidgetBlock'
import { HELE_KATALOG, KATALOG } from './harness/fladeKatalog'

const mode = new URLSearchParams(location.search).get('mode') === 'code' ? 'code' : 'chat'
const t0 = performance.now()
declare const __WEB_BUILD__: boolean
document.body.dataset.webBuild = String(__WEB_BUILD__)
const katalog = new URLSearchParams(location.search).has('alle') ? HELE_KATALOG : KATALOG
;(window as unknown as { __prompts: string[] }).__prompts = []

function Klar() {
  useLayoutEffect(() => {
    ;(window as unknown as { __mountMs: number }).__mountMs = performance.now() - t0
    requestAnimationFrame(() => requestAnimationFrame(() => {
      ;(window as unknown as { __paintMs: number }).__paintMs = performance.now() - t0
      document.body.dataset.klar = '1'
    }))
  }, [])
  return null
}

createRoot(document.getElementById('root')!).render(
  <FladeKontrolContext.Provider value={mode === 'chat'}>
    <WidgetPrompt.Provider value={mode === 'chat' ? (p: string) => { (window as unknown as { __prompts: string[] }).__prompts.push(p) } : null}>
      <div style={{ maxWidth: 720, margin: '8px auto' }}>
        {Object.entries(katalog).map(([type, spec]) => (
          <section key={type} data-type={type}>
            <NativeRichBlock code={JSON.stringify(spec)} />
          </section>
        ))}
        <Klar />
      </div>
    </WidgetPrompt.Provider>
  </FladeKontrolContext.Provider>,
)
