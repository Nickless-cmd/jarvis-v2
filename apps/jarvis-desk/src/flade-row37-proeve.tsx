/// <reference types="vite/client" />
/**
 * Browser-prøve for acceptrække 37: «stable component references».
 * Produktionens `ChatFlowPresentation` i en scrollbar beholder. Prøven (Python/Playwright,
 * tests/test_ui_row37_stable_refs_browser.py) kalder `window.__saet(...)` for at opdatere/omordne
 * besvarelsesblokkene og måler fokus + scrollTop + DOM-node-identitet i ægte Chromium.
 */
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/raekkevisning.css'
import './styles/app.css'
import './styles/transcript-ydelse.css'
import { ChatFlowPresentation } from './components/rich/ChatFlowPresentation'
import { SettingsProvider } from './contexts/SettingsContext'
import type { ContentBlock } from './lib/sseProtocol'

const flade = (navn: string) =>
  '```jarvis-ui\n' + JSON.stringify({ type: 'control', title: navn, fields: [{ kind: 'slider', bind: 'v' + navn, label: 'Skyder ' + navn, min: 1, max: 24, step: 1, value: 8 }] }) + '\n```'
const fyld = (n: number) => Array.from({ length: n }, (_, i) => `Afsnit ${i + 1} med fyldtekst der gør siden høj nok til at rulle.`).join('\n\n')

/** Byggeklods: tre ens opbyggede svarblokke; `rev` ændrer teksten uden at ændre blokId. */
export function bloeg(id: string, rev: number): ContentBlock {
  return { type: 'text', phase: 'final_answer', blokId: 'b-' + id, text: `Blok ${id} rev ${rev}.\n\n${fyld(12)}\n\n${flade(id)}\n\nSlut ${id}.` } as ContentBlock
}

function Harness() {
  const [blocks, setBlocks] = useState<ContentBlock[]>([bloeg('P', 0), bloeg('Q', 0)])
  useEffect(() => {
    ;(window as unknown as { __saet: (b: ContentBlock[]) => void }).__saet = setBlocks
    ;(window as unknown as { __bloeg: typeof bloeg }).__bloeg = bloeg
    document.body.dataset.klar = '1'
  }, [])
  return (
    <SettingsProvider>
      <div id="rulle" className="transcript" style={{ height: 360, overflowY: 'auto', display: 'block', border: '1px solid #888' }}>
        <ChatFlowPresentation
          mode="living" density="compact" blocks={blocks} streaming={false} status="done"
          finalAnswerStarted runId="row37-run" paceFinalAnswer={false} flushFinalAnswer
        />
      </div>
    </SettingsProvider>
  )
}

createRoot(document.getElementById('root')!).render(<Harness />)
