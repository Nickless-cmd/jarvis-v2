/** Isolated fold measurement using the real mode-specific MessageRow renderer. */
import { StrictMode, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import { RAEKKE_KEY } from '../lib/visningsPref'
import { PACE_MODE_KEY } from '../lib/streamPacing'
import '../styles/app.css'
import '../styles/raekkevisning.css'
import '../styles/liveness.css'
localStorage.setItem(RAEKKE_KEY, '1')
localStorage.setItem(PACE_MODE_KEY, 'chat')
import type { ContentBlock } from '../lib/sseProtocol'
import type { StreamStatus } from '../lib/streamReducer'
import type { ApiConfig } from '../lib/api'

const config: ApiConfig = {
  apiBaseUrl: 'https://api.srvlab.dk',
  authToken: 'harness', // noqa: literal-credential — dummy, intet kald går gennem den
}

const MODE = new URLSearchParams(location.search).get('mode') === 'code' ? 'code' : 'chat'
const PROTOKOL = { code_answer_protocol: 1 as const }

const SLUT: ContentBlock = {
  type: 'text',
  text: 'Slutbeskeden begynder efter foldstart og fortsætter mens folden glider.',
  phase: 'final_answer',
  ...PROTOKOL,
}
const SLUT_START: ContentBlock =
  { ...SLUT, code_answer_start: true }

function rundeBlokke(runde = 0): ContentBlock[] {
  return Array.from({ length: 3 }, (_, i) => ({
    type: 'tool_use' as const,
    id: `r${runde}-kald-${i}`,
    name: 'bash',
    input: { command: `echo trin ${i}` },
    status: 'done' as const,
    result: 'ok',
  }))
}

type Fase = 'arbejde' | 'svar' | 'slut'

function Harness() {
  const [fase, setFase] = useState<Fase>('arbejde')
  const arbejde = fase === 'arbejde'
  const slut = fase === 'slut'

  // Runden er den samme hele vejen: samme id, samme rækkefølge. Kun svaret
  // kommer til, så foldens indhold ikke ændrer sig af en anden grund end
  // folden selv.
  const blocks: ContentBlock[] =
    fase === 'arbejde' ? [...rundeBlokke()] : [...rundeBlokke(), SLUT_START]

  const w = window as unknown as Record<string, unknown>
  w.__fase = (n: Fase) => setFase(n)
  w.__mode = MODE

  return (
    <SettingsProvider initialConfig={config}><div className="transcript" style={{ padding: '24px', maxWidth: '760px' }}>
      <MessageRow role="assistant" presentation={MODE}
        blocks={blocks}
        density="full"
        // Fase 2 er kernen: transporten kører STADIG mens svaret begynder.
        streaming={!slut}
        status={(slut ? 'done' : 'working') as StreamStatus}
        finalAnswerStarted={!arbejde}
        arbejdeEfterSvar={false}
        runId="fold-run"
        turId="fold-tur"
        turStart={Date.now() - 4000}
        beskedId="fold-besked"
        config={config}
      />
    </div></SettingsProvider>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Harness />
  </StrictMode>,
)
