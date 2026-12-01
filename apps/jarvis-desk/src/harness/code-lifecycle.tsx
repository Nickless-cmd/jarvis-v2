/** Browser fixture for the production CodeView → MessageRow path.
 * No presentation doubles: SSE events use the production reducer, pacing,
 * markdown, round renderer, styles and settings. No backend/model requests.
 */
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CodeMessageRows } from '../components/code/CodeMessageRows'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import { initialStreamState, liveBlokke, streamReducer } from '../lib/streamReducer'
import type { ContentBlock, StreamEvent } from '../lib/sseProtocol'
import { RAEKKE_KEY } from '../lib/visningsPref'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/liveness.css'
import '../styles/raekkevisning.css'
import '../styles/chat-reading.css'

declare const __BUILD_ID__: string
localStorage.setItem(RAEKKE_KEY, '1')
type Snapshot = { blocks: ContentBlock[]; streaming: boolean; answer?: boolean; rolling?: boolean }
declare global {
  interface Window {
    codeLifecycle: {
      reset: (id: string, mode?: 'code' | 'chat') => void
      event: (event: StreamEvent) => void
      snapshot: (value: Snapshot) => void
      saved: () => void
      build: { id: string; web: boolean }
    }
  }
}
function Harness() {
  const [stream, setStream] = useState(initialStreamState)
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [id, setId] = useState('audit')
  const [mode, setMode] = useState<'code' | 'chat'>('code')
  const [saved, setSaved] = useState(false)
  window.codeLifecycle = {
    reset: (next, nextMode = 'code') => {
      setId(next); setMode(nextMode); setStream(initialStreamState()); setSnapshot(null); setSaved(false)
    },
    event: (event) => { setSnapshot(null); setStream((s) => streamReducer(s, event)) },
    snapshot: setSnapshot,
    saved: () => setSaved(true),
    build: { id: __BUILD_ID__, web: __WEB_BUILD__ },
  }
  const blocks = snapshot?.blocks ?? liveBlokke(stream)
  const streaming = snapshot?.streaming ?? (stream.status === 'working')
  return <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
    <main style={{ width: 'min(780px, 95vw)', padding: 24, margin: '0 auto' }} data-fixture-mode={mode}>
      <h1 style={{ fontSize: 16 }}>Code Mode — arbejdsrundernes kontinuitet</h1>
      {mode === 'chat' ? <MessageRow key={id} presentation="chat" role="assistant" blocks={blocks}
        density="compact" streaming={!saved && streaming} runId={id} turId={id}
        status={streaming ? 'working' : 'done'} finalAnswerStarted={snapshot?.answer ?? stream.finalAnswerStarted} />
        : <CodeMessageRows
          messages={saved ? [{ id: `saved:${id}`, role: 'assistant', content: blocks,
            created_at: '2026-11-30T12:00:00Z', run_id: id }] : []}
          savedProps={(message) => ({ presentation: 'code', role: 'assistant', blocks: message.content,
            density: 'compact', streaming: false, runId: id, beskedId: message.id, varighedSekunder: 12 })}
          live={saved ? null : { id, props: {
            presentation: 'code', role: 'assistant', blocks, density: 'compact', streaming,
            status: streaming ? 'working' : 'done', finalAnswerStarted: snapshot?.answer ?? (stream.finalAnswerStarted || stream.svarLaast),
            arbejdeEfterSvar: stream.arbejdeEfterSvar, runId: id, turId: id, beskedId: id,
            elapsedMs: 12000, varighedSekunder: 12, tokens: 240,
            rundeEtiketter: stream.rundeEtiketter, tankeResumeer: stream.tankeResumeer,
          } }} />}

    </main>
  </SettingsProvider>
}
createRoot(document.getElementById('root')!).render(<Harness />)
