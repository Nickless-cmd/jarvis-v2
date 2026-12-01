/**
 * BROWSER-HARNESS — den levende arbejdsbeskrivelse, målt i rigtig Chromium.
 *
 * ## Hvad den monterer
 *
 * Den ÆGTE `RaekkeTranskript` — ikke en efterligning af dens markup. Det er
 * den komponent der tegner rundelinjen i code mode, så en måling her siger
 * noget om produktionsvejen og ikke om en kopi af den.
 *
 * ## Hvad den eksponerer
 *
 *   window.__sætStep(s)      → serverens næste `working_step`
 *   window.__sætStreaming(b) → turen slutter (false) eller fortsætter (true)
 *   window.__sætBlokke(b)    → kaldene i runden (status running/done)
 *
 * ## Kontrakten der måles (Bjørn 1/12-2026)
 *
 * 1. Linjen bærer beskrivelsen — der er INGEN voksende trin-liste under den.
 * 2. Et nyt `working_step` afløser det forrige med den bløde crossfade.
 * 3. Beskrivelsen bliver i nutid mens runden afventer sin syntese — også når
 *    det seneste kald er `done` (`koerer` er falsk).
 * 4. Først når runden er AFSLUTTET, skifter beskrivelsen til datid.
 * 5. Trinnene er stadig tilgængelige i folden.
 */
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import '../styles/raekkevisning.css'
import { RaekkeTranskript } from '../components/rich/RaekkeTranskript'
import { SettingsProvider } from '../contexts/SettingsContext'
import { RAEKKE_KEY } from '../lib/visningsPref'
import type { ContentBlock } from '../lib/sseProtocol'

localStorage.setItem(RAEKKE_KEY, '1')

const kald = (id: string, status: 'running' | 'done'): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: `echo ${id}` },
  status,
  ...(status === 'done' ? { result: 'ok', roundComplete: true } : {}),
})

const START: ContentBlock[] = [kald('t1', 'done'), kald('t2', 'running')]

function App() {
  const [step, setStep] = useState('Læser RaekkeTranskript.tsx')
  const [streaming, setStreaming] = useState(true)
  const [blocks, setBlocks] = useState<ContentBlock[]>(START)
  const w = window as unknown as Record<string, unknown>
  w.__sætStep = setStep
  w.__sætStreaming = setStreaming
  w.__sætBlokke = setBlocks
  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
      <div className="raekkevisning" style={{ width: 760, padding: 16 }}>
        <RaekkeTranskript blocks={blocks} streaming={streaming} workingStep={step} />
      </div>
    </SettingsProvider>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
