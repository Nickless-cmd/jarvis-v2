/**
 * BROWSER-HARNESS — hovedfoldets ÆGTE åbn→luk-overgang.
 *
 * ## Hvorfor denne findes
 *
 * `turhoved.tsx` sender `streaming: false` i sin LIVE-tilstand. Med
 * `aaben = aabenManuelt ?? ((streaming || (explicitProtocol && !svarFaerdigPacet)) && …)`
 * er foldet derfor LUKKET fra første frame i den harness, og enhver måling af
 * en fold-animation dér har målt en container der aldrig var åben.
 *
 * Denne harness kan ÅBNE foldet, fordi den starter i den tilstand appen selv
 * starter i: `streaming: true`, `finalAnswerStarted: false`. Den går derefter
 * gennem præcis de tre faser produktionen gennemløber, så overgangen måles på
 * det tidspunkt den faktisk sker — ikke på et tidspunkt vi selv har opdigtet:
 *
 *   1. `arbejde` — turen kører, svaret er ikke begyndt. Foldet er ÅBENT.
 *   2. `svar`    — svaret begynder, transporten kører stadig. Foldet LUKKER.
 *   3. `slut`    — transporten er slut. Containeren skal fortsat findes.
 *
 * Fase 2 er den interessante: det er dér `aaben` skifter, mens containeren
 * stadig er i DOM'en. Falder `turenKoerer` i SAMME frame, afmonteres
 * containeren, og der er intet at animere — det er den hypotese der måles.
 *
 * `?mode=code` bruger den eksplicitte protokol (`code_answer_protocol`), så
 * begge præsentationsstier måles.
 */
import { StrictMode, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import { ChatFlowPresentation } from '../components/rich/ChatFlowPresentation'
import type { ContentBlock } from '../lib/sseProtocol'
import type { StreamStatus } from '../lib/streamReducer'
import type { ApiConfig } from '../lib/api'

const config: ApiConfig = {
  apiBaseUrl: 'https://api.srvlab.dk',
  authToken: 'harness', // noqa: literal-credential — dummy, intet kald går gennem den
}

const MODE = new URLSearchParams(location.search).get('mode') === 'code' ? 'code' : 'chat'
const PROTOKOL = MODE === 'code' ? { code_answer_protocol: 1 as const } : {}

const SLUT: ContentBlock = {
  type: 'text',
  text: 'Slutbeskeden, som skal begynde sin ordanimation EFTER foldet er gennemført.',
  phase: 'final_answer',
  ...PROTOKOL,
}
const SLUT_START: ContentBlock =
  MODE === 'code' ? { ...SLUT, code_answer_start: true } : SLUT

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
    <div className="transcript" style={{ padding: '24px', maxWidth: '760px' }}>
      <ChatFlowPresentation
        blocks={blocks}
        mode="living"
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
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Harness />
  </StrictMode>,
)
