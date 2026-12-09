/** Browser fixture for the production CodeView → MessageRow path.
 * No presentation doubles: SSE events use the production reducer, pacing,
 * markdown, round renderer, styles and settings. No backend/model requests.
 */
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CodeMessageRows } from '../components/code/CodeMessageRows'
import { MessageRow } from '../components/rich/MessageRow'
import { measurePresentation } from './presentation-measurement'
import { SettingsProvider } from '../contexts/SettingsContext'
import { initialStreamState, liveBlokke, streamReducer } from '../lib/streamReducer'
import type { ContentBlock, StreamEvent } from '../lib/sseProtocol'
import { foldToolResults } from '../lib/foldToolResults'
import { PACE_MODE_KEY } from '../lib/streamPacing'
import { RAEKKE_KEY } from '../lib/visningsPref'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/liveness.css'
import '../styles/raekkevisning.css'
import '../styles/chat-reading.css'

declare const __BUILD_ID__: string
localStorage.setItem(RAEKKE_KEY, '1')
localStorage.setItem(PACE_MODE_KEY, 'chat')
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
  const [narrow, setNarrow] = useState(false)
  const generation = useRef(0)
  const measurement = useRef<ReturnType<typeof measurePresentation> | null>(null)
  const [report, setReport] = useState('')
  useEffect(() => {
    measurement.current = measurePresentation(document.querySelector('main')!)
    return () => measurement.current?.stop()
  }, [id])
  async function play(nextMode: 'code' | 'chat', delay = 50) {
    const generationId = ++generation.current
    const run = `continuity-${generationId}`
    setId(run); setMode(nextMode); setStream(initialStreamState()); setSnapshot(null); setSaved(false); setReport('')
    const emit = (event: StreamEvent) => setStream(s => streamReducer(s, event))
    const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))
    emit({ type: 'message_start', message: { id: run, session_id: null, model: 'offline-fixture', provider: 'fixture', lane: 'primary', usage: { input_tokens: 0, output_tokens: 0 } } })
    let index = 0
    for (let round = 1; round <= 6; round++) {
      if (generation.current !== generationId) return
      const roundKey = `${run}:round:${round}`
      emit({ type: 'system_event', kind: 'round_start', payload: { run_id: run, round_key: roundKey } })
      emit({ type: 'content_block_start', index, content_block: { type: 'text', text: '', phase: round >= 4 ? 'final_answer' : 'commentary', code_answer_protocol: 1, code_answer_start: round === 4, round_key: roundKey } })
      const message = round === 4 ? 'Slutbesked. Den første kontrol er færdig. Syntese 4 tilføjer det nye resultat. ' : `Syntese ${round}. ${round < 4 ? 'Jeg undersøger næste afhængighed.' : 'Det nye fund er nu verificeret.'} `
      for (let offset = 0; offset < message.length; offset += 7) {
        if (generation.current !== generationId) return
        emit({ type: 'content_block_delta', index, delta: { type: 'text_delta', text: message.slice(offset, offset + 7) } })
        await wait(offset === 14 ? 500 : delay)
      }
      emit({ type: 'content_block_stop', index }); index++
      if (round < 6) {
        emit({ type: 'content_block_start', index, content_block: { type: 'tool_use', id: `tool-${round}`, name: 'read_file', input: { path: `fixture-${round}.txt` }, round_key: roundKey } })
        index++
        await wait(900)
        emit({ type: 'content_block_start', index, content_block: { type: 'tool_result', tool_use_id: `tool-${round}`, status: 'completed', content: 'Verified fixture', is_error: false, round_key: roundKey } }); index++
        emit({ type: 'system_event', kind: 'round_complete', payload: { run_id: run, round_key: roundKey } })
        await wait(700)
      }
    }
    emit({ type: 'message_stop' })
  }
  function legacyCase(nextMode: 'code' | 'chat') {
    generation.current++
    const blocks: ContentBlock[] = []
    for (let i = 0; i < 12; i++) {
      blocks.push({ type: 'text', text: `Arbejdssyntese ${i + 1}. Jeg undersøger næste afhængighed.`, phase: i === 0 ? 'final_answer' : 'commentary', roundKey: `legacy:round:${i}` })
      blocks.push({ type: 'tool_use', id: `legacy-${i}`, name: 'read_file', input: {}, status: 'done', roundKey: `legacy:round:${i}` })
    }
    blocks.push({ type: 'text', text: 'Intern opsamling før leverancen.', phase: 'final_answer', roundKey: 'legacy:round:12' })
    blocks.push({ type: 'text', text: 'Slutbesked. Alle tolv kontroller er gennemført.', phase: 'final_answer', delivery: 'terminal', roundKey: 'legacy:round:12' })
    setId(`legacy-${nextMode}-${generation.current}`); setMode(nextMode); setSaved(true)
    setSnapshot({ blocks: foldToolResults(blocks.map(b => ({ ...b, round_key: 'roundKey' in b ? b.roundKey : undefined }))), streaming: false, answer: true }); setReport('')
  }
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
    <main style={{ width: narrow ? 'min(370px, 95vw)' : 'min(780px, 95vw)', padding: 24, margin: '0 auto' }} data-fixture-mode={mode}>
      <h1 style={{ fontSize: 16 }}>Rækkevisning · jævnstrøm · offline SSE</h1>
      <nav style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button onClick={() => legacyCase('chat')}>Legacy Chat</button>
        <button onClick={() => legacyCase('code')}>Legacy Code</button>
        <button onClick={() => void play('chat')}>Start Chat</button>
        <button onClick={() => void play('code')}>Start Code</button>
        <button onClick={() => void play(mode, 5)}>Hurtig transport</button>
        <button onClick={() => setNarrow(v => !v)}>Bred/smal</button>
        <button onClick={() => { generation.current++; setStream(s => streamReducer(s, { type: 'message_stop' })) }}>Stop fixture</button>
        <button onClick={() => setSaved(true)}>Historik</button>
        <button onClick={() => setReport(JSON.stringify(measurement.current?.report()))}>Måling</button>
      </nav>
      {mode === 'chat' ? <MessageRow key={id} presentation="chat" role="assistant" blocks={blocks}
        density="compact" streaming={!saved && streaming} runId={id} turId={id}
        paceFinalAnswer={!saved} status={streaming ? 'working' : 'done'} finalAnswerStarted={snapshot?.answer ?? stream.finalAnswerStarted} />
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

      {report ? <output id="presentation-measurement" style={{ display: 'block', overflowWrap: 'anywhere', fontSize: 10 }}>{report}</output> : null}
    </main>
  </SettingsProvider>
}
createRoot(document.getElementById('root')!).render(<Harness />)
