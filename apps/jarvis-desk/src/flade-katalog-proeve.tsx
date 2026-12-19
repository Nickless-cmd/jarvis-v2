/// <reference types="vite/client" />
/**
 * Browser-harness e1 (acceptrækkerne 25, 72, 73, 75): hele fladekataloget i Chat- eller Code-tilstand
 * (`?mode=chat|code`) i en RIGTIG Chromium. Samme komponent og samme CSS som produktionen; ingen API.
 * Serveres kun af vite dev-server.
 *
 * Række 71 (skærmlæser): `?dyn=1` skifter `hostMessageIsStreaming` til true 3 s EFTER load, så
 * status-linjen (`.flade-status`, role=status aria-live=polite) opstår som en ægte ændring en
 * skærmlæser skal formidle; `?fejl=1` lader valgkortets provider svare med et fejlet udfald, så
 * fejlfladen (`.native-handling-fejl`) vises ved tryk. Begge er slået fra som standard.
 */
import { createRoot } from 'react-dom/client'
import { useEffect, useLayoutEffect, useState } from 'react'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import { FladeKontrolContext, NativeRichBlock } from './components/rich/NativeRichBlock'
import { WidgetPrompt } from './components/rich/WidgetBlock'
import { HELE_KATALOG, KATALOG } from './harness/fladeKatalog'
import type { FladeUdfald } from './lib/fladeHandling'

const params = new URLSearchParams(location.search)
const mode = params.get('mode') === 'code' ? 'code' : 'chat'
const t0 = performance.now()
declare const __WEB_BUILD__: boolean
document.body.dataset.webBuild = String(__WEB_BUILD__)
const katalog = params.has('alle') ? HELE_KATALOG : KATALOG
const dyn = params.has('dyn')
const fejl = params.has('fejl')
;(window as unknown as { __prompts: string[] }).__prompts = []

const fejletUdfald: FladeUdfald = { status: 'failed', kode: 'tool_failed', besked: '', retryable: true }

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

/** `?dyn=1`: beskeden går fra «skrevet» til «skrives stadig» 3 s efter load — en ægte tilstandsændring. */
function Proeve() {
  const [skriver, setSkriver] = useState(false)
  useEffect(() => {
    if (!dyn) return
    const t = setTimeout(() => setSkriver(true), 3000)
    return () => clearTimeout(t)
  }, [])
  return (
    <FladeKontrolContext.Provider value={mode === 'chat'}>
      <WidgetPrompt.Provider value={mode === 'chat' ? (p: string) => {
        ;(window as unknown as { __prompts: string[] }).__prompts.push(p)
        return fejl ? fejletUdfald : undefined
      } : null}>
        <div style={{ maxWidth: 720, margin: '8px auto' }}>
          {Object.entries(katalog).map(([type, spec]) => (
            <section key={type} data-type={type}>
              <NativeRichBlock code={JSON.stringify(spec)} hostMessageIsStreaming={skriver} />
            </section>
          ))}
          <Klar />
        </div>
      </WidgetPrompt.Provider>
    </FladeKontrolContext.Provider>
  )
}

createRoot(document.getElementById('root')!).render(<Proeve />)
