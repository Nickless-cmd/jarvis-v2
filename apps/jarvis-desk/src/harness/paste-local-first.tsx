/**
 * Harness: local-first paste i rigtig Chromium (side-9264959262).
 *
 * jsdom har ingen layout-motor og kun `fake-indexeddb`. Her kører den UÆNDREDE Composer og
 * PasteReferenceChip mod browserens ÆGTE IndexedDB, så reload-persistens, chip-udseende og
 * netværkstælling kan måles som brugeren oplever dem. Kun serveren er simuleret.
 *
 * Styring fra konsollen / javascript_tool:  window.__paste = { server, setMode, setOnline }
 *   server.calls  — alle /paste-kald (method + path), så «nul GET» kan måles
 *   setMode('ok' | 'toolarge')  — hvad POST /paste svarer
 *   setOnline(false|true)       — navigator.onLine + 'online'-hændelse
 */
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import '../styles/app.css'
import { Composer } from '../components/shell/Composer'
import { PasteReferenceChip } from '../components/rich/PasteReferenceChip'
import { PermissionProvider } from '../contexts/PermissionContext'
import { SettingsContext, type SettingsContextValue } from '../contexts/SettingsContext'

const cfg = { apiBaseUrl: location.origin, authToken: 't' }
const role = (new URLSearchParams(location.search).get('role') as 'owner' | 'member') || 'owner'
const auth = { role, user_id: 'u1', canonical_user_id: 'u1', display_name: 'Harness' }

interface Call { method: string; path: string }
const server = { pastes: new Map<string, string>(), calls: [] as Call[], mode: 'ok' as 'ok' | 'toolarge' }
let online = true
Object.defineProperty(navigator, 'onLine', { get: () => online, configurable: true })
const realFetch = window.fetch.bind(window)
window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = new URL(String(input), location.origin)
  if (!url.pathname.startsWith('/paste')) {
    // Alt andet Composeren spørger om: tomt, gyldigt svar.
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
  }
  const method = init?.method ?? 'GET'
  server.calls.push({ method, path: url.pathname })
  const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } })
  if (method === 'POST') {
    if (server.mode === 'toolarge') return json({ detail: 'too large' }, 413)
    const text = (JSON.parse(String(init?.body)) as { text: string }).text
    const id = 'srv' + [...text].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7).toString(16)
    server.pastes.set(id, text)
    const n = text.replace(/\n$/, '').split('\n').length
    return json({ paste_id: id, reference: `[paste:${id} +${n} linjer]`, line_count: n })
  }
  const id = decodeURIComponent(url.pathname.split('/')[2] ?? '')
  const text = server.pastes.get(id)
  return text === undefined ? json({ detail: 'Paste not found' }, 404) : json({ id, text, line_count: 30, created_at: '' })
}
void realFetch
;(window as unknown as Record<string, unknown>).__paste = {
  server,
  setMode: (m: 'ok' | 'toolarge') => { server.mode = m },
  setOnline: (v: boolean) => { online = v; if (v) window.dispatchEvent(new Event('online')) },
}

function Harness() {
  const [sendt, setSendt] = useState<string[]>([])
  return (
    <SettingsContext.Provider value={{ auth } as unknown as SettingsContextValue}>
      <PermissionProvider>
        <div style={{ maxWidth: 760, margin: '24px auto', display: 'grid', gap: 16 }}>
          <div data-testid="sendt" style={{ display: 'grid', gap: 10 }}>
            {sendt.map((b, i) => (
              <div key={i} className="bubble" style={{ padding: 8, border: '1px solid var(--line)', borderRadius: 8 }}>
                {b.split('\n').map((l, j) => {
                  const m = /^\[paste:([A-Za-z0-9_-]+) \+(\d+) linjer\]$/.exec(l)
                  return m ? <div key={j}><PasteReferenceChip pasteId={m[1]!} lineCount={Number(m[2])} config={cfg} /></div> : <div key={j}>{l}</div>
                })}
              </div>
            ))}
          </div>
          <Composer
            streaming={false} onSend={(t) => setSendt((s) => [...s, t])} onStop={() => {}} model="m"
            config={cfg} showPermissions={false} getSessionId={async () => 's1'}
            sessionId="s1" draftKey="chat" isOwner={role === 'owner'}
          />
        </div>
      </PermissionProvider>
    </SettingsContext.Provider>
  )
}
createRoot(document.getElementById('root')!).render(<Harness />)
