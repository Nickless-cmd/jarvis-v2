/**
 * BROWSER-HARNESS — working steps over MINDST TRE runder (1/12-2026).
 *
 * Den forrige harness målte én runde og turens afslutning. Det er ikke den
 * komplette kontrakt: Bjørn kræver at den levende beskrivelse følger HVER
 * runde, at efterladte runder ikke påvirkes af senere steps, og at datid
 * først indtræder ved den KONKRETE rundes visuelle overdragelse.
 *
 * ## Hvad den monterer
 *
 * Den ÆGTE `RaekkeTranskript` — samme komponent som `MessageRow` tegner
 * rundelinjen med. Overdragelsen styres med `skjulAktivRunde`, præcis det
 * signal `MessageRow` giver videre fra `usePacingWorkLine`; harnessen
 * efterligner ikke en anden mekanisme.
 *
 * ## Eksponeret til målingen
 *
 *   __sæt({ blocks, streaming, workingStep, skjulAktivRunde, rundeEtiketter })
 */
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/raekkevisning.css'
import { RaekkeTranskript } from '../components/rich/RaekkeTranskript'
import { SettingsProvider } from '../contexts/SettingsContext'
import { RAEKKE_KEY } from '../lib/visningsPref'
import type { ContentBlock } from '../lib/sseProtocol'

localStorage.setItem(RAEKKE_KEY, '1')

type Tilstand = {
  blocks: ContentBlock[]
  streaming: boolean
  workingStep: string | null
  skjulAktivRunde: boolean
  rundeEtiketter: Record<string, string>
}

const kald = (id: string, status: 'running' | 'done', navn = 'bash'): ContentBlock => ({
  type: 'tool_use', id, name: navn, input: { command: `echo ${id}` },
  status,
  ...(status === 'done' ? { result: 'ok', roundComplete: true } : {}),
})

const START: Tilstand = {
  blocks: [kald('a1', 'running')],
  streaming: true,
  workingStep: 'Læser RaekkeTranskript.tsx',
  skjulAktivRunde: false,
  rundeEtiketter: {},
}

function App() {
  const [t, setT] = useState<Tilstand>(START)
  const w = window as unknown as Record<string, unknown>
  w.__sæt = (patch: Partial<Tilstand>) => setT((prev) => ({ ...prev, ...patch }))
  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
      <div className="raekkevisning" id="flade" style={{ width: 760, padding: 16 }}>
        <RaekkeTranskript
          blocks={t.blocks}
          streaming={t.streaming}
          workingStep={t.workingStep}
          skjulAktivRunde={t.skjulAktivRunde}
          rundeEtiketter={t.rundeEtiketter} />
      </div>
    </SettingsProvider>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
