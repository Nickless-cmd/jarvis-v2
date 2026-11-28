/** Provider-free visual audit (code explicitly opts into its transcript variant). Real reducer, pacing and presentation components. */
import { useReducer } from 'react'
import { createRoot } from 'react-dom/client'
import { flushSync } from 'react-dom'
import { MessageRow } from '../components/rich/MessageRow'
import { initialStreamState, liveChatBlokke, streamReducer } from '../lib/streamReducer'
import type { StreamEvent } from '../lib/sseProtocol'
import { RAEKKE_KEY } from '../lib/visningsPref'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/raekkevisning.css'
import '../styles/turhoved.css'

declare global {
  interface Window {
    lifecycleAudit: { dispatch: (event: StreamEvent) => void; web: boolean }
  }
}

localStorage.setItem(RAEKKE_KEY, '1')
function Audit() {
  const [state, dispatch] = useReducer(streamReducer, undefined, initialStreamState)
  window.lifecycleAudit = { dispatch: (event) => flushSync(() => dispatch(event)), web: __WEB_BUILD__ }
  return <main style={{ maxWidth: 820, margin: '24px auto', padding: 24 }}>
    {(['code', 'chat'] as const).map((presentation) => <section key={presentation} id={presentation}>
      <h2>{presentation === 'chat' ? 'Chat — arbejdsrunder (Desk / PWA)' : 'Code — særskilt transkriptkontrol'}</h2>
      <MessageRow role="assistant" presentation={presentation} density="compact"
        blocks={liveChatBlokke(state)} runId={state.activeRunId} turStart={state.turStart}
        streaming={['working', 'reconnecting', 'hung'].includes(state.status)} status={state.status}
        finalAnswerStarted={state.finalAnswerStarted} paceFinalAnswer={state.status === 'done'} />
    </section>)}
  </main>
}

createRoot(document.getElementById('root')!).render(<Audit />)
