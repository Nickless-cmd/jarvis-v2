/** Acceptance probe against the INSTALLED AppImage and normal Desk profile.
 * Real provider/server. Only the response transport is fault-injected.
 * Does not modify canonical model text or application source.
 */
import { _electron } from 'playwright'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { execFileSync } from 'node:child_process'
const out = process.env.PROBE_OUTPUT
if (!out) throw new Error('PROBE_OUTPUT is required')
mkdirSync(out, { recursive: true })
const config = JSON.parse(readFileSync('/home/bs/.config/J.A.R.V.I.S./config.json', 'utf8'))
const api = config.apiBaseUrl.replace(/\/$/, '')
const headers = { Authorization: `Bearer ${config.authToken}`, 'Content-Type': 'application/json', 'X-Jarvis-Klient':'desk', 'X-Jarvis-Klientversion':'0.6.589' }
const req = async (path, body) => {
  const r = await fetch(api + path, { method: body ? 'POST' : 'GET', headers, ...(body ? { body: JSON.stringify(body) } : {}) })
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`)
  return r.json()
}
const active = await req('/chat/active-runs')
if (active.session_ids?.length) throw new Error('An existing turn is active; refusing to restart Desk')
const app = await _electron.launch({ executablePath: '/home/bs/Applications/J.A.R.V.I.S.AppImage', args: ['--no-sandbox'], timeout: 60000 })
await app.firstWindow()
let page
for (let i = 0; i < 200 && !page; i++) {
 page = app.windows().find(p => p.url().startsWith('file:') && !p.url().includes('#'))
 if (!page) await new Promise(r => setTimeout(r, 100))
}
if (!page) throw new Error('Desk main window unavailable')
await app.evaluate(({ BrowserWindow }) => { for (const w of BrowserWindow.getAllWindows()) if (!w.webContents.getURL().includes('#')) { w.show(); w.focus() } })
const url = page.url().split('?')[0].split('#')[0]
const context = app.context()
const report = { version: await app.evaluate(({ app }) => app.getVersion()), executable: '/home/bs/Applications/J.A.R.V.I.S.AppImage', modes: {} }
if (report.version !== '0.6.589') throw new Error('Wrong installed version: ' + report.version)
const prompt = `Dette er en godkendt visningstest i Desk med ægte modelkald. Ingen filer må ændres, ingen beskeder må sendes til andre. Følg denne sekventielle prøve; kald read_file direkte med de kendte stier. Der er med vilje flere runder for at teste visningen.
1. Læs /media/projects/jarvis-v2/README.md.
2. Skriv en kort arbejdssyntese på 80–140 tegn, begyndende med KORT-SYNTESE. Læs derefter /media/projects/jarvis-v2/apps/jarvis-desk/package.json.
3. Undtagelsesvis i denne grænsetest: skriv én sammenhængende arbejdssyntese på 500–650 tegn, begyndende med LANG-SYNTESE og sluttende med RESTEN-ER-BEVARET. Brug almindelig dansk prosa uden markdown, og beskriv hvad næste læsning afklarer. Den er stadig arbejde, ikke slutsvar. Sæt [[jarvis:commentary]] før den. Læs derefter /media/projects/jarvis-v2/AGENTS.md. Hele syntesen skal komme FØR dette kald.
4. Begynd nu slutsvaret med [[jarvis:answer]] på egen linje og derefter SLUTSVAR-START. Skriv mindst 400 tegn om de læste oplysninger. Kald derefter read_file på /media/projects/jarvis-v2/apps/jarvis-desk/package.json som en sen kontrol i samme tur.
5. Fortsæt svaret med SEN-TILFOEJELSE og forklar kort resultatet af den sene kontrol. Afslut med TEST-FAERDIG. Gentag ikke tidligere tekst og sæt ikke endnu en svarmarkør.`
let recording = false, captureLoop, frames = []
try {
 for (const mode of (process.env.PROBE_MODES || 'chat,code').split(',')) {
  const created = await req('/chat/sessions', { title: `Fold sikkerhedsnet ${mode}`, kind: mode })
  const session = created.session ?? created
  const sid = session.session_id ?? session.id
  const initialize = ({ sid, mode }) => {
   localStorage.setItem('jarvis-desk:provChoice', 'deepseek')
   localStorage.setItem('jarvis-desk:model', 'deepseek-v4-flash')
   localStorage.setItem('jarvis-desk:activeSession', sid)
   if (mode === 'code') {
    localStorage.setItem('jarvis-desk:lastCodeSession', sid)
    localStorage.setItem('jarvis-desk:activeSession:code', sid)
   }
   const stats = window.__safety = { frames: [], blocks: {}, breaks: 0, suppressed: 0, requests: [], samples: [] }
   const original = window.fetch
   window.fetch = async (...args) => {
    const response = await original(...args)
    const url = String(args[0])
    if (!/\/chat\/(stream\/v2|runs\/[^/]+\/subscribe)/.test(url) || !response.body || !response.ok) return response
    stats.requests.push({ url, method: args[1]?.method || 'GET' })
    const reader = response.body.getReader(), decoder = new TextDecoder(), encoder = new window.TextEncoder()
    let pending = '', failNext = false
    return new Response(new window.ReadableStream({
     async pull(controller) {
      if (failNext) { void reader.cancel().catch(() => {}); controller.error(new TypeError('Acceptance transport interruption')); return }
      for (;;) {
       const chunk = await reader.read()
       if (chunk.done) { if (pending) controller.enqueue(encoder.encode(pending)); controller.close(); return }
       pending += decoder.decode(chunk.value, { stream: true })
       const parts = pending.split(/\r?\n\r?\n/); pending = parts.pop() || ''
       if (!parts.length) continue
       const result = parts.map(frame => frame.split('\n').map(line => {
        if (!line.startsWith('data:')) return line
        let event; try { event = JSON.parse(line.slice(5)) } catch { return line }
        stats.frames.push(event)
        if (event.type === 'content_block_start') stats.blocks[event.index] = { ...event.content_block }
        if (event.type === 'content_block_delta' && event.delta?.type === 'text_delta') {
         const block = stats.blocks[event.index]
         if (block?.type === 'text') block.text = (block.text || '') + event.delta.text
        }
        if (event.kind === 'final_answer_start') { stats.suppressed++; return 'data: ' + JSON.stringify({ ...event, kind: 'acceptance_signal_withheld' }) }
        return line
       }).join('\n')).join('\n\n') + '\n\n'
       const blocks = Object.values(stats.blocks)
       const answer = blocks.some(b => b.code_answer_start || b.delivery === 'terminal')
       const long = blocks.some(b => b.type === 'text' && Array.from(b.text || '').length > 350)
       if ((stats.breaks === 0 && long && !answer) || (stats.breaks === 1 && answer)) { stats.breaks++; failNext = true }
       controller.enqueue(encoder.encode(result)); return
      }
     }, cancel(reason) { return reader.cancel(reason) },
    }, { highWaterMark: 0 }), { status: response.status, headers: response.headers })
   }
   window.__safetyTimer = setInterval(() => {
    stats.samples.push({ time: performance.now(),
     syntheses: [...document.querySelectorAll('.rv-mellem')].map(e => ({ text: e.textContent, truncated: e.dataset.synthesisTruncated === 'true' })),
     fold: document.querySelector('.chat-flow-gruppe-ydre')?.getAttribute('data-aaben'),
     answer: document.querySelector('.chat-flow-answer')?.textContent || '',
    })
   }, 100)
  }
  await page.evaluate(({sid,mode}) => {
   localStorage.setItem('jarvis-desk:provChoice','deepseek'); localStorage.setItem('jarvis-desk:model','deepseek-v4-flash');
   localStorage.setItem('jarvis-desk:activeSession',sid);
   if(mode==='code') { localStorage.setItem('jarvis-desk:lastCodeSession',sid); localStorage.setItem('jarvis-desk:activeSession:code',sid) }
  }, {sid,mode})
  await page.goto(`${url}?session=${encodeURIComponent(sid)}`, { waitUntil: 'domcontentloaded' })
  if (mode === 'code') { await page.locator('.mode-dd-btn').first().click(); await page.getByRole('option', { name: 'Code', exact: true }).click() }
  await page.locator('textarea').first().waitFor({ timeout: 60000 })
  await page.evaluate(initialize, {sid,mode})
  if (!await page.evaluate(()=>!!window.__safety)) throw new Error('Probe instrumentation unavailable')
  const dir = join(out, mode); mkdirSync(dir, { recursive: true }); frames = []; recording = true
  captureLoop = (async () => { while (recording) { const t = performance.now(); try { const file = join(dir, `${String(frames.length).padStart(6,'0')}.png`); await page.screenshot({path:file}); frames.push({file,t}) } catch { /* Window may navigate between capture frames. */ } await new Promise(r=>setTimeout(r,150)) } })()
  await page.locator('textarea').first().fill(prompt); await page.locator('textarea').first().press('Enter')
  await page.waitForFunction(() => document.querySelector('.chat-flow-answer')?.textContent?.includes('TEST-FAERDIG'), null, {timeout: 300000})
  await page.waitForFunction(() => [...document.querySelectorAll('.msg-block')].some(e => e.getAttribute('data-rail-id')?.startsWith('message-') && e.textContent?.includes('TEST-FAERDIG')), null, {timeout: 60000})
  await page.waitForTimeout(1000)
  const data = await page.evaluate(() => { clearInterval(window.__safetyTimer); return window.__safety })
  await page.locator('button.rv-tur').last().click(); await page.waitForTimeout(1200)
  data.expanded = await page.locator('.rv-mellem').allTextContents()
  await page.screenshot({path:join(out,`${mode}-expanded.png`)})
  data.sessionId = data.frames.find(e => e.type === 'message_start')?.message?.session_id || sid
  report.modes[mode] = data
  writeFileSync(join(out,'measurement.json'), JSON.stringify(report,null,2))
  data.canonical = await req(`/chat/sessions/${encodeURIComponent(data.sessionId)}`)
  await page.evaluate(({sid,mode}) => { if(mode==='code') { localStorage.setItem('jarvis-desk:lastCodeSession',sid); localStorage.setItem('jarvis-desk:activeSession:code',sid) } }, {sid:data.sessionId,mode})
  await page.goto(`${url}?session=${encodeURIComponent(data.sessionId)}`, {waitUntil:'domcontentloaded'})
  if(mode==='code') { await page.locator('.mode-dd-btn').first().click(); await page.getByRole('option',{name:'Code',exact:true}).click() }
  await page.waitForFunction(() => document.querySelector('.chat-flow-answer')?.textContent?.includes('TEST-FAERDIG'),null,{timeout:60000})
  data.reloaded = await page.locator('.rv-mellem').allTextContents()
  data.answerAfterReload = await page.locator('.chat-flow-answer').allTextContents()
  const reloadHead = page.locator('button.rv-tur').last()
  if (await reloadHead.getAttribute('aria-expanded') !== 'true') await reloadHead.click()
  await page.waitForTimeout(1000)
  data.expandedAfterReload = await page.locator('.rv-mellem').allTextContents()

  recording = false; await captureLoop
  report.modes[mode] = data
  writeFileSync(join(out,'measurement.json'), JSON.stringify(report,null,2))
  const listing = frames.map((f,i)=>`file '${f.file}'\nduration ${Math.max(.02,((frames[i+1]?.t ?? f.t+160)-f.t)/1000)}`).join('\n')
  writeFileSync(join(dir,'frames.txt'),listing+'\n')
  execFileSync('ffmpeg',['-v','error','-f','concat','-safe','0','-i',join(dir,'frames.txt'),'-vsync','vfr','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libopenh264','-pix_fmt','yuv420p','-y',join(out,`${mode}.mp4`)])
  report.modes[mode] = data
  writeFileSync(join(out,'measurement.json'), JSON.stringify(report,null,2))
  const saved = data.canonical.session.messages.filter(m=>m.role==='assistant').at(-1).content_json
  const boundary = saved.findIndex(b=>b.code_answer_start || b.delivery==='terminal')
  const originalWork = saved.slice(0,boundary).filter(b=>b.type==='text' && b.text.trim()).map(b=>b.text.trim())
  assert(originalWork.some(t=>Array.from(t).length>350), 'Real long synthesis missing')
  assert.deepEqual(data.expanded.map(t=>t.trim()),originalWork)
  assert.deepEqual(data.expandedAfterReload.map(t=>t.trim()),originalWork)
  assert(data.samples.every(s=>s.syntheses.every(t=>Array.from(t.text).length<=350)))
  const folds=data.samples.map(s=>s.fold).filter(f=>f!=null).filter((f,i,a)=>i===0||f!==a[i-1])
  assert.deepEqual(folds,['true','false'])
  assert.equal(data.breaks,2); assert(data.suppressed>=1)
  assert.equal(data.requests.filter(r=>r.method==='POST').length,1)
  assert(data.answerAfterReload.join('').includes('TEST-FAERDIG'))
  console.log(mode, 'completed', 'breaks='+data.breaks, 'suppressed='+data.suppressed)
 }
} catch (error) {
 try { writeFileSync(join(out,'failure.json'), JSON.stringify({error:String(error), url:page.url(), text:await page.locator('body').innerText(), stats:await page.evaluate(()=>window.__safety)},null,2)); await page.screenshot({path:join(out,'failure.png')}) } catch { /* Preserve the original probe failure if diagnostics fail. */ }
 throw error
} finally {
 recording = false; if (captureLoop) await captureLoop.catch(()=>{})
 writeFileSync(join(out,'measurement.json'),JSON.stringify(report,null,2))
 await app.evaluate(({app})=>{setTimeout(()=>app.exit(0),50)}).catch(()=>{})
 await app.close().catch(()=>{})
}
