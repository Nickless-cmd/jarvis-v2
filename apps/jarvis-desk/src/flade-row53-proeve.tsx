/// <reference types="vite/client" />
/**
 * Browser-prøve for acceptrække 53: «historical snapshot distinct from live projection».
 *
 * Forbinder produktionens egne komponenter direkte til en lokal FastAPI-server i
 * ægte headless Chromium:
 *  - `case=widgets`: to `WidgetBlock`-instanser i samme klient (historisk snapshot
 *    uden live-deskriptor vs live-projektion over produktionens `streamWidgetLive`
 *    + dokument-bunden `MessageChannel`-bro).
 *  - `case=sse`: produktionens `StreamProvider` (`startStream` + `streamReducer` +
 *    `snapshotResync` → `SessionContext.refreshMessages`) + `ChatFlowPresentation`
 *    mod serverens `project_sse_stream` + `flade_surface_provenance` (live-projektion
 *    med bundet `flade_surface_release` vs historisk replay → `projection_omitted`
 *    → hentning af persisteret historisk snapshot fra `GET /chat/sessions/{sid}`).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/raekkevisning.css'
import './styles/app.css'
import { ChatFlowPresentation } from './components/rich/ChatFlowPresentation'
import { WidgetBlock } from './components/rich/WidgetBlock'
import { SessionContext, type LocalMessage, type SessionContextValue } from './contexts/SessionContext'
import { SettingsProvider } from './contexts/SettingsContext'
import { StreamProvider } from './contexts/StreamContext'
import { useStream } from './hooks/useStream'
import { getSession, type ApiConfig } from './lib/api'

const params = new URLSearchParams(location.search)
const kase = params.get('case') || 'widgets'
const apiBaseUrl = params.get('api') || ''
const authToken = params.get('token') || 'row53-test-token'

function WidgetsHarness() {
  const snapId = params.get('snap') || 'att-snap-53'
  const liveId = params.get('live') || 'att-live-53'
  const config = useMemo<ApiConfig>(() => ({ apiBaseUrl, authToken }), [])

  useEffect(() => {
    document.body.dataset.klar = '1'
  }, [])

  return (
    <SettingsProvider>
      <main id="row53-widgets" style={{ maxWidth: 820, margin: '16px auto', display: 'grid', gap: '16px' }}>
        <section data-panel="historical" aria-label="Historisk snapshot-flade">
          <WidgetBlock block={{ attachment_id: snapId, filename: 'snapshot.html' }} config={config} />
        </section>
        <section data-panel="live" aria-label="Live-projektion-flade">
          <WidgetBlock block={{ attachment_id: liveId, filename: 'live.html' }} config={config} />
        </section>
      </main>
    </SettingsProvider>
  )
}

function messageText(m: LocalMessage): string {
  return (m.content || [])
    .filter((b): b is Extract<typeof b, { type: 'text' }> => Boolean(b && b.type === 'text'))
    .map((b) => b.text)
    .join('')
}

function SseInner({
  sessionId,
  scenario,
  historicalMessages,
  refreshCount,
}: {
  sessionId: string
  scenario: string
  historicalMessages: LocalMessage[]
  refreshCount: number
}) {
  const stream = useStream()
  const sentRef = useRef(false)

  useEffect(() => {
    if (sentRef.current) return
    sentRef.current = true
    stream.send(scenario, { sessionId, mode: 'chat' })
  }, [scenario, sessionId, stream])

  useEffect(() => {
    const state = {
      scenario,
      status: stream.status,
      activeRunId: stream.activeRunId,
      refreshCount,
      historicalCount: historicalMessages.length,
      historicalTexts: historicalMessages.map(messageText),
      liveTexts: stream.blocks
        .filter((b): b is Extract<typeof b, { type: 'text' }> => Boolean(b && b.type === 'text'))
        .map((b) => b.text),
    }
    ;(window as unknown as { __row53: typeof state }).__row53 = state
    document.body.dataset.klar = '1'
  }, [scenario, stream.status, stream.activeRunId, stream.blocks, refreshCount, historicalMessages])

  const streaming = stream.status === 'working'

  return (
    <main id="row53-sse" data-scenario={scenario} data-status={stream.status} style={{ maxWidth: 780, margin: '16px auto' }}>
      <section data-view-kind="historical-snapshot" aria-label="Historisk snapshot">
        {historicalMessages.length > 0 && (
          <p data-testid="historical-snapshot-heading">Historisk snapshot (persisteret)</p>
        )}
        {historicalMessages.map((m) => (
          <article key={m.id} data-testid="historical-snapshot-message" data-message-id={m.id}>
            {messageText(m)}
          </article>
        ))}
      </section>
      <section data-view-kind="live-projection" aria-label="Live-projektion">
        <ChatFlowPresentation
          mode="living"
          density="compact"
          blocks={stream.blocks}
          streaming={streaming}
          status={stream.status}
          finalAnswerStarted={stream.finalAnswerStarted}
          arbejdeEfterSvar={stream.arbejdeEfterSvar}
          runId={stream.activeRunId || 'row53-run'}
          turId={stream.turId}
          paceFinalAnswer={false}
          flushFinalAnswer
        />
      </section>
    </main>
  )
}

function SseHarness() {
  const sessionId = params.get('session') || 'sess-row53'
  const scenario = params.get('scenario') || 'live'
  const config = useMemo(() => ({ apiBaseUrl, authToken }), [])
  const [historicalMessages, setHistoricalMessages] = useState<LocalMessage[]>([])
  const [refreshCount, setRefreshCount] = useState(0)

  const refreshMessages = useCallback(async () => {
    setRefreshCount((n) => n + 1)
    const detail = await getSession(config, sessionId)
    if (!detail) return
    const assistantMsgs = (detail.messages || []).filter((m) => m.role === 'assistant')
    setHistoricalMessages(assistantMsgs)
  }, [config, sessionId])

  const sessionValue = useMemo<SessionContextValue>(() => ({
    sessions: [],
    activeId: sessionId,
    messages: historicalMessages,
    loading: false,
    loadFejl: '',
    ikkeDelt: false,
    genindlaes: () => { void refreshMessages() },
    select: () => {},
    newChat: () => {},
    skiftMode: () => {},
    create: async () => { throw new Error('unused') },
    rename: async () => {},
    remove: async () => {},
    setPinned: async () => {},
    setArchived: async () => {},
    setWorkspace: async () => {},
    releaseWorkspace: async () => {},
    refresh: async () => { await refreshMessages() },
    refreshMessages,
    appendOptimistic: () => {},
    reconcile: () => {},
  }), [sessionId, historicalMessages, refreshMessages])

  return (
    <SettingsProvider>
      <SessionContext.Provider value={sessionValue}>
        <StreamProvider config={config}>
          <SseInner
            sessionId={sessionId}
            scenario={scenario}
            historicalMessages={historicalMessages}
            refreshCount={refreshCount}
          />
        </StreamProvider>
      </SessionContext.Provider>
    </SettingsProvider>
  )
}

createRoot(document.getElementById('root')!).render(
  kase === 'sse' ? <SseHarness /> : <WidgetsHarness />,
)
