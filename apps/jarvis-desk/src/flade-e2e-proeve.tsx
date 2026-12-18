/// <reference types="vite/client" />
/**
 * E2E browser-harness e1 (acceptrækkerne 32, 34, 36, 67): forbinder produktionens
 * `startStream` + `streamReducer` + `ChatFlowPresentation` + `udførDeferredTool` +
 * `NativeRichBlock` direkte til en lokal FastAPI-server i ægte headless Chromium.
 */
import { useEffect, useReducer, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/raekkevisning.css'
import './styles/app.css'
import { ChatFlowPresentation } from './components/rich/ChatFlowPresentation'
import { FladeKontrolContext, NativeRichBlock } from './components/rich/NativeRichBlock'
import { SettingsProvider } from './contexts/SettingsContext'
import { FladeDeferredTurnContext } from './lib/fladeDeferredTurn'
import { udførDeferredTool } from './lib/fladeHandling'
import { startStream, type StreamControl } from './lib/streamClient'
import { initialStreamState, liveChatBlokke, streamReducer } from './lib/streamReducer'

const params = new URLSearchParams(location.search)
const kase = params.get('case') || 'stream'
const apiBaseUrl = params.get('api') || ''
const authToken = params.get('token') || 'test-token'

function StreamHarness() {
  const mode = params.get('mode') === 'code' ? 'code' : 'chat'
  const scenario = params.get('scenario') || 'row32'
  const [state, dispatch] = useReducer(streamReducer, undefined, initialStreamState)
  const [override, setOverride] = useState<'error' | 'interrupted' | null>(null)
  const [completeCount, setCompleteCount] = useState(0)
  const [errorCount, setErrorCount] = useState(0)
  const [interruptedCount, setInterruptedCount] = useState(0)
  const [events, setEvents] = useState<string[]>([])
  const ctrlRef = useRef<StreamControl | null>(null)

  useEffect(() => {
    const e2e = {
      status: override ?? state.status,
      completeCount,
      errorCount,
      interruptedCount,
      events,
      svarLaast: state.svarLaast,
      finalAnswerStarted: state.finalAnswerStarted,
      abort: () => {
        ctrlRef.current?.abort()
        setOverride('interrupted')
        setInterruptedCount((n) => n + 1)
      },
    }
    ;(window as unknown as { __e2e: typeof e2e }).__e2e = e2e
  }, [override, state, completeCount, errorCount, interruptedCount, events])

  useEffect(() => {
    const ctrl = startStream(
      {
        apiBaseUrl,
        authToken,
        sessionId: 'e2e-session',
        message: scenario,
        mode,
        autoReconnect: false,
      },
      {
        onEvent: (ev) => {
          setEvents((prev) => [...prev, ev.type])
          dispatch(ev)
        },
        onError: () => {
          setErrorCount((n) => n + 1)
          setOverride('error')
        },
        onInterrupted: () => {
          setInterruptedCount((n) => n + 1)
          setOverride('interrupted')
        },
        onComplete: () => {
          setCompleteCount((n) => n + 1)
        },
      },
    )
    ctrlRef.current = ctrl
    document.body.dataset.klar = '1'
    return () => ctrl.abort()
  }, [mode, scenario])

  const effectiveStatus = override ?? state.status
  const streaming = effectiveStatus === 'working' || effectiveStatus === 'streaming'
  const blocks = liveChatBlokke(state)

  return (
    <SettingsProvider>
      <main id="e2e-stage" data-mode={mode} data-status={effectiveStatus} style={{ maxWidth: 760, margin: '16px auto' }}>
        <ChatFlowPresentation
          mode="living"
          density="compact"
          blocks={blocks}
          streaming={streaming}
          status={effectiveStatus}
          finalAnswerStarted={state.finalAnswerStarted}
          arbejdeEfterSvar={state.arbejdeEfterSvar}
          runId={state.runId || 'e2e-run'}
          turId={state.turId}
          paceFinalAnswer={false}
          flushFinalAnswer
        />
      </main>
    </SettingsProvider>
  )
}

function Row67Harness() {
  const cid = params.get('cid') || 'c67'
  const mid1 = params.get('mid1') || 'm67-1'
  const mid2 = params.get('mid2') || 'm67-2'
  const spec1 = JSON.stringify({ type: 'tool', title: 'Kort 1', tool: 'list_side_tasks', arguments: {}, label: 'Kør 1' })
  const spec2 = JSON.stringify({ type: 'tool', title: 'Kort 2', tool: 'list_side_tasks', arguments: {}, label: 'Kør 2' })

  useEffect(() => {
    document.body.dataset.klar = '1'
  }, [])

  const mkDeferred = (mid: string) => ({
    accountId: '',
    conversationId: cid,
    sourceMessageId: mid,
    run: (req: Parameters<typeof udførDeferredTool>[1]) =>
      udførDeferredTool({ apiBaseUrl, authToken }, req),
  })

  return (
    <FladeKontrolContext.Provider value>
      <main id="e2e-row67" style={{ maxWidth: 720, margin: '16px auto' }}>
        <div data-surface="one">
          <FladeDeferredTurnContext.Provider value={mkDeferred(mid1)}>
            <NativeRichBlock code={spec1} />
          </FladeDeferredTurnContext.Provider>
        </div>
        <div data-surface="two">
          <FladeDeferredTurnContext.Provider value={mkDeferred(mid2)}>
            <NativeRichBlock code={spec2} />
          </FladeDeferredTurnContext.Provider>
        </div>
      </main>
    </FladeKontrolContext.Provider>
  )
}

createRoot(document.getElementById('root')!).render(
  kase === 'row67' ? <Row67Harness /> : <StreamHarness />,
)
