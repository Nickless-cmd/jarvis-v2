import { useEffect, useMemo } from 'react'
import { createRoot } from 'react-dom/client'
import { SessionProvider } from './contexts/SessionContext'
import { SettingsProvider } from './contexts/SettingsContext'
import { StreamProvider } from './contexts/StreamContext'
import { useSessions } from './hooks/useSessions'
import { useStream } from './hooks/useStream'

const params = new URLSearchParams(location.search)
const sessionId = params.get('session')!

// No history polling or custom refresh function: only the production providers.
function Probe() {
  const session = useSessions()
  const stream = useStream()
  useEffect(() => { session.select(sessionId) }, [session.select])
  return (
    <main data-status={stream.status}>
      <button disabled={session.loading || session.activeId !== sessionId}
        onClick={() => stream.send('row44', { sessionId, mode: 'chat' })}>Send</button>
      <section id="history">
        {session.messages.map(message => <article key={message.id}>{message.content.map((block, i) =>
          block.type === 'text' ? <p key={i}>{block.text}</p> : null)}</article>)}
      </section>
    </main>
  )
}

function App() {
  const config = useMemo(() => ({ apiBaseUrl: params.get('api')!, authToken: params.get('token')! }), [])
  return <SettingsProvider><SessionProvider config={config}><StreamProvider config={config}>
    <Probe />
  </StreamProvider></SessionProvider></SettingsProvider>
}

createRoot(document.getElementById('root')!).render(<App />)
