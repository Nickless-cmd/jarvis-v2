/** Isolated Chromium check. All API traffic is fulfilled here, never sent to Jarvis. */
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { createServer } from 'vite'

const frames = [
  { type: 'message_start', message: { id: '', session_id: 's', model: 'm', provider: 'p', lane: 'l', usage: { input_tokens: 0, output_tokens: 0 } } },
  { type: 'system_event', kind: 'run', payload: { run_id: 'run' } },
  { type: 'content_block_start', index: 0, content_block: { type: 'thinking', thinking: '' } },
  { type: 'content_block_delta', index: 0, delta: { type: 'thinking_delta', thinking: 'PRIVATE' } },
  { type: 'content_block_stop', index: 0 },
  { type: 'content_block_start', index: 1, content_block: { type: 'text', text: '', phase: 'final_answer', code_answer_start: true, blok_id: 'abc' } },
  { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: ' ' } },
  { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'Første tekst' } },
  { type: 'content_block_stop', index: 1 },
  { type: 'message_stop' },
]
const entry = `
import { createRoot } from 'react-dom/client'
import { useState } from 'react'
import { SettingsProvider } from './contexts/SettingsContext'
import { StreamProvider } from './contexts/StreamContext'
import { PermissionProvider } from './contexts/PermissionContext'
import { useStream } from './hooks/useStream'
import { useSendeKoe } from './hooks/useSendeKoe'
import { Composer } from './components/shell/Composer'
import { MessageRow } from './components/rich/MessageRow'
import './styles/tokens.css'
import './styles/app.css'
import './styles/chat-flow.css'
import './styles/raekkevisning.css'
const config = { apiBaseUrl: location.origin, authToken: crypto.randomUUID() }
const mode = location.search.slice(1)
function Chat() {
  const stream = useStream()
  const [online, setOnline] = useState(false)
  const queue = useSendeKoe({ arbejder: false, online, sessionId: 's', send: (text, opts) =>
    stream.send(text, { sessionId: 's', mode, timing: opts.timing }) })
  return <main style={{ width: 800, margin: '220px auto 0' }}>
    <Composer model="m" isOwner sessionId="s" draftKey={mode} config={config}
      getSessionId={async () => 's'} onSend={queue.sendEllerKoe} onStop={()=>{}} streaming={false} />
    <button id="release" onClick={()=>setOnline(true)}>Kø {queue.items.length}</button>
    <div id="output"><MessageRow blocks={stream.blocks} role="assistant" density="compact"
      presentation={mode} status={stream.status} streaming={stream.status==='working'}
      runId={stream.activeRunId} turId={stream.turId} finalAnswerStarted={stream.finalAnswerStarted} /></div>
  </main>
}
createRoot(document.getElementById('root')).render(<SettingsProvider>
  <StreamProvider config={config}><PermissionProvider><Chat /></PermissionProvider></StreamProvider>
</SettingsProvider>)
`
const browser = await chromium.launch()
const server = await createServer({ mode: process.argv.includes('--web') ? 'web' : 'development',
  server: { host: '127.0.0.1', port: 0, strictPort: false, hmr: false },
  plugins: [{ name: 'timing-test', enforce: 'pre', load(id) { if (id.endsWith('/src/main.tsx')) return entry } }] })
try {
  await server.listen()
  const origin = server.resolvedUrls.local[0]
  for (const [mode, scenario] of [['chat', 'normal'], ['code', 'normal'], ['chat', 'offscreen'], ['code', 'no_text'], ['chat', 'old_server'], ['code', 'hidden']]) {
    const page = await browser.newPage()
    page.setDefaultTimeout(12000)
    const submissions = [], reports = [], errors = []
    page.on('pageerror', e => errors.push(e.message))
    await page.route('**/*', route => {
      const req = route.request()
      const url = new URL(req.url())
      if (url.origin !== new URL(origin).origin) return route.abort()
      if (!['fetch', 'xhr'].includes(req.resourceType())) return route.continue()
      if (url.pathname === '/central/continuity-v1') {
        return route.fulfill({ json: scenario === 'old_server' ? { status: 'ok' } :
          { status: 'ok', ttft: { version: 1, enabled: true } } })
      }
      if (url.pathname === '/chat/stream/v2') {
        submissions.push(req)
        const events = scenario === 'no_text' ? [...frames.slice(0, 5), frames.at(-1)] : frames
        const trace_id = req.postDataJSON().trace_id
        const marked = events.map((e, i) => i === 0 ? { ...e, jarvis_tt: { trace_id, run_id: 'wrapper', client_linked: true } }
          : i === 7 ? { ...e, jarvis_tt: { trace_id, attempt: 2, block: 1, seq: 2 } } : e)
        const body = marked.map(e => 'event: ' + e.type + '\ndata: ' + JSON.stringify(e) + '\n\n').join('')
        return route.fulfill({ contentType: 'text/event-stream', body })
      }
      if (url.pathname === '/chat/turn-timeline/client') {
        reports.push(req.postDataJSON())
        return route.fulfill({ status: 204 })
      }
      return route.fulfill({ json: { session_ids: [] } })
    })
    try {
      await page.goto(origin + '?' + mode)
      if (scenario === 'offscreen') await page.addStyleTag({ content: '#output { transform: translateY(3000px) }' })
      await page.getByLabel('Tilføj', { exact: true }).click()
      await page.getByText('Mål næste svar').click()
      await page.getByText(scenario === 'old_server' ? /Måling utilgængelig/ : 'Måler næste svar').waitFor()
      const field = page.locator('textarea').first()
      await field.fill('PRIVATE')
      if (mode === 'chat') await field.press('Enter')
      else await page.getByLabel('Send', { exact: true }).click()
      await page.getByText('Kø 1').waitFor()
      assert.equal(submissions.length, 0)
      await page.waitForTimeout(100)
      if (scenario === 'hidden') await page.evaluate(() => {
        Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
        document.dispatchEvent(new window.Event('visibilitychange'))
        delete document.visibilityState
        document.dispatchEvent(new window.Event('visibilitychange'))
      })
      const response = page.waitForResponse(r => r.url().endsWith(scenario === 'old_server'
        ? '/chat/stream/v2' : '/chat/turn-timeline/client'), { timeout: 5000 })
      await page.locator('#release').click()
      await response
      assert.equal(submissions.length, 1)
      if (scenario === 'old_server') {
        assert.equal('trace_id' in submissions[0].postDataJSON(), false)
        await page.getByText('Første tekst').first().waitFor()
        assert.equal(reports.length, 0)
        console.log(mode, scenario, 'ok')
        continue
      }
      assert.equal(reports.length, 1)
      const [report] = reports
      assert.equal(report.trace_id, submissions[0].postDataJSON().trace_id)
      assert.equal(report.client.mode, mode)
      assert.equal(report.client.type, process.argv.includes('--web') ? 'pwa' : 'desk')
      assert.equal(report.run_id, 'wrapper')
      assert.equal(report.session_id, 's')
      assert.equal(JSON.stringify(report).includes('PRIVATE'), false)
      assert.equal(JSON.stringify(report).includes('Første'), false)
      assert.ok(report.marks_ms.c1 >= 100)
      if (scenario !== 'no_text') {
        assert.equal(report.matched.block, 1)
        assert.equal(report.matched.seq, 2)
        assert.ok(report.marks_ms.c1 <= report.marks_ms.c2 && report.marks_ms.c2 <= report.marks_ms.processed)
        assert.ok(report.marks_ms.commit >= report.marks_ms.processed)
      }
      if (scenario === 'normal') {
        assert.ok(!Object.values(report.flags).some(Boolean))
        assert.ok(report.marks_ms.c3 > report.marks_ms.commit)
        assert.equal(await page.getByText('Første tekst').first().isVisible(), true)
      } else {
        assert.equal(report.flags.hidden, scenario === 'hidden')
        assert.equal(report.flags.out_of_view, scenario === 'offscreen')
        if (scenario === 'no_text') assert.equal(report.matched, null)
        assert.equal(report.marks_ms.c3, null)
      }
      assert.deepEqual(errors, [])
      await page.getByLabel('Tilføj', { exact: true }).click()
      await page.getByText('Mål næste svar', { exact: true }).waitFor()
      console.log(mode, scenario, report.client.type, report.client.build, 'ok')
    } catch (e) {
      console.error(errors, reports, (await page.locator('body').innerText()).slice(0, 500))
      throw e
    } finally { await page.close() }
  }
} finally { await browser.close(); await server.close() }
