/** Én realistisk Code Mode-tur — brugeroplevelsen, ikke en isoleret kontrakt.
 * Usage: node scripts/verify-code-realistic.mjs URL OUT [desk|pwa]
 */
import { chromium, _electron } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const [url, output = '/tmp/jcl-realistic', client = 'pwa'] = process.argv.slice(2)
mkdirSync(output, { recursive: true })
const errors = [], checks = [], stages = []
let browser, electron, context, page
const options = { recordVideo: { dir: resolve(output, 'video'), size: { width: 1000, height: 900 } } }

if (client === 'desk') {
  const main = resolve(output, 'electron-fixture.cjs')
  writeFileSync(main, `const {app,BrowserWindow}=require('electron');\napp.commandLine.appendSwitch('disable-renderer-backgrounding');\napp.commandLine.appendSwitch('ozone-platform','x11');\napp.commandLine.appendSwitch('disable-gpu');\napp.whenReady().then(()=>{const w=new BrowserWindow({width:1020,height:950,show:false,webPreferences:{backgroundThrottling:false,contextIsolation:true,nodeIntegration:false}});w.loadURL(${JSON.stringify(url)});});`)
  const env = { ...process.env, DISPLAY: process.env.DISPLAY || ':0' }
  delete env.ELECTRON_RUN_AS_NODE
  electron = await _electron.launch({ executablePath: resolve('node_modules/electron/dist/electron'), args: ['--no-sandbox', main], env, ...options })
  context = electron.context(); page = await electron.firstWindow()
  await page.waitForLoadState('networkidle')
} else {
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || '/home/bs/.cache/ms-playwright/chromium-1208/chrome-linux64/chrome' })
  context = await browser.newContext({ viewport: { width: 1000, height: 900 }, ...options })
  page = await context.newPage(); await page.goto(url, { waitUntil: 'networkidle' })
}
page.on('pageerror', (e) => errors.push(String(e)))
await page.waitForFunction(() => !!window.codeLifecycle)
const build = await page.evaluate(() => window.codeLifecycle.build)

await page.evaluate(() => {
  const ids = new WeakMap(); let next = 0
  const id = (e) => { if (!e) return null; if (!ids.has(e)) ids.set(e, ++next); return ids.get(e) }
  const visual = (e) => {
    const r = e.getBoundingClientRect(); let top = r.top, bottom = r.bottom, opacity = 1
    for (let p = e; p; p = p.parentElement) {
      const s = getComputedStyle(p), box = p.getBoundingClientRect()
      if (s.display === 'none' || s.visibility === 'hidden') return { h: r.height, visible: 0, opacity: 0, y: r.y }
      opacity *= Number(s.opacity)
      if (/(hidden|clip|scroll|auto)/.test(s.overflowY)) { top = Math.max(top, box.top); bottom = Math.min(bottom, box.bottom) }
    }
    return { h: r.height, visible: Math.max(0, bottom - top), opacity, y: r.y }
  }
  window.__life = { frames: [], stage: 'ready', stopped: false, id, visual, mutations: [] }
  const selectors = '.rv-arbejdsrunde,.rv-mellem,.rv-svar-tekst,.rv-svar-tekst p,[data-tanke]'
  new MutationObserver((records) => {
    for (const record of records) for (const [kind, nodes] of [['mount', record.addedNodes], ['unmount', record.removedNodes]]) {
      for (const node of nodes) if (node instanceof Element) {
        const all = [...(node.matches(selectors) ? [node] : []), ...node.querySelectorAll(selectors)]
        for (const e of all) window.__life.mutations.push({ stage: window.__life.stage, kind, node: id(e), class: e.className })
      }
    }
  }).observe(document.querySelector('main'), { childList: true, subtree: true })
  const sample = () => {
    if (window.__life.stopped) return
    const rounds = [...document.querySelectorAll('.rv-arbejdsrunde')].map((e) => ({
      id: id(e), state: e.dataset.roundState, ...visual(e),
      text: (e.textContent || '').slice(0, 90),
      steps: [...e.querySelectorAll('.rv-trin')].map((t) => t.textContent),
    }))
    const syntheses = [...document.querySelectorAll('.rv-mellem')].map((e) => ({ id: id(e), text: (e.textContent || '').slice(0, 120), ...visual(e) }))
    const answer = document.querySelector('.rv-svar-tekst p') ? { id: id(document.querySelector('.rv-svar-tekst p')), text: document.querySelector('.rv-svar-tekst p').textContent, ...visual(document.querySelector('.rv-svar-tekst p')) } : null
    const head = document.querySelector('.rv-gruppe-ydre') ? { h: document.querySelector('.rv-gruppe-ydre').getBoundingClientRect().height, aaben: document.querySelector('.rv-gruppe-ydre').getAttribute('data-aaben') } : null
    window.__life.frames.push({ t: performance.now(), stage: window.__life.stage, rounds, syntheses, answer, head })
    requestAnimationFrame(sample)
  }
  requestAnimationFrame(sample)
})

const check = (name, ok, evidence) => checks.push({ name, ok: !!ok, evidence })
const wait = (ms) => page.waitForTimeout(ms)
const stage = async (name) => { stages.push(name); await page.evaluate((n) => { window.__life.stage = n }, name) }
const event = async (...events) => page.evaluate((evts) => { for (const e of evts) window.codeLifecycle.event(e) }, events)
let index = 0, run = 'realistic'
const thought = async (text) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'thinking', thinking: '' } }, { type: 'content_block_delta', index: i, delta: { type: 'thinking_delta', thinking: text } }, { type: 'content_block_stop', index: i }) }
const tool = async (id, name = 'bash', input = { command: 'git status' }) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'tool_use', id, name, input } }) }
const result = async (id) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'tool_result', tool_use_id: id, status: 'done', content: 'ok' } }) }
const complete = async (ids) => event({ type: 'system_event', kind: 'round_complete', payload: { run_id: run, tool_use_ids: ids } })
const text = async (value, { answer = false, terminal = false, chunks = 1, uneven = false } = {}) => {
  const i = index++
  await event({ type: 'content_block_start', index: i, content_block: { type: 'text', text: '', phase: answer ? 'final_answer' : 'commentary', code_answer_protocol: 1, ...(answer ? { code_answer_start: true } : {}), ...(terminal ? { delivery: 'terminal' } : {}) } })
  if (answer) await event({ type: 'system_event', kind: 'code_answer_boundary', payload: { run_id: run, index: i } })
  const size = Math.ceil(value.length / chunks)
  for (let start = 0; start < value.length; start += size) {
    await event({ type: 'content_block_delta', index: i, delta: { type: 'text_delta', text: value.slice(start, start + size) } })
    if (chunks > 1) await wait(uneven ? [15, 120, 35, 180][start / size % 4] : 30)
  }
  await event({ type: 'content_block_stop', index: i })
}

await page.evaluate(() => window.codeLifecycle.reset('realistic', 'code')); await wait(40)
await event({ type: 'message_start', message: { id: 'realistic', model: 'fixture', provider: 'ollama', lane: 'visible', session_id: 'fixture', usage: { input_tokens: 0, output_tokens: 0 } } })

// Runde 1 — ét kald, så brugeren ser hvad der sker
await stage('runde-1')
await thought('Jeg skal først se hvad der faktisk ligger i worktreen, før jeg rører noget.')
await tool('r1-a', 'bash', { command: 'git status --porcelain' })
await wait(700)
await result('r1-a'); await wait(250)
await complete(['r1-a']); await wait(600)
check('runde 1 står som sin egen linje', (await page.locator('.rv-arbejdsrunde').count()) === 1)

// Syntese A — mellemsvaret mellem to runder
await stage('syntese-a')
await text('Worktreen er ren og står på den commit jeg forlod. Nu læser jeg de to filer der afgør om løkken hænger sammen.', { chunks: 4, uneven: true })
await wait(900)
check('syntese A står mellem runderne', (await page.locator('.rv-mellem').count()) === 1)

// Runde 2 — tre parallelle kald
await stage('runde-2-parallel')
await thought('De tre filer kan læses uafhængigt af hinanden, så de hører i samme runde.')
await tool('r2-a', 'read_file', { path: 'MarkdownRenderer.tsx' })
await tool('r2-b', 'read_file', { path: 'raekkeModel.ts' })
await tool('r2-c', 'read_file', { path: 'RaekkeTranskript.tsx' })
await wait(800)
await result('r2-a'); await wait(120); await result('r2-b'); await wait(120); await result('r2-c')
await wait(300)
await complete(['r2-a', 'r2-b', 'r2-c']); await wait(700)
const afterParallel = await page.locator('.rv-arbejdsrunde').count()
check('parallelle kald giver én runde, ikke tre', afterParallel === 2, { afterParallel })

// Syntese B
await stage('syntese-b')
await text('Alle tre steder peger på den samme identitet: `blokId` findes allerede, men blev aldrig sendt videre. Det er den kobling jeg retter, og den kræver ingen ny model.', { chunks: 5, uneven: true })
await wait(900)
check('syntese B står som sin egen blok', (await page.locator('.rv-mellem').count()) === 2)

// Runde 3 — arbejde efter svaret er begyndt
await stage('runde-3')
await thought('Så retter jeg koblingen og verificerer at typecheck og tests stadig er grønne.')
await tool('r3-a', 'edit_file', { path: 'BlocksRenderer.tsx' })
await wait(600)
await result('r3-a'); await wait(200)
await tool('r3-b', 'bash', { command: 'npx tsc --noEmit' })
await wait(600)
await result('r3-b'); await wait(200)
await complete(['r3-a', 'r3-b']); await wait(700)
check('runde 3 er en tredje selvstændig linje', (await page.locator('.rv-arbejdsrunde').count()) === 3)

// Afsluttende svar → hovedfold
await stage('hovedfold')
await text('Koblingen er nu forankret i den eksisterende blokidentitet, og både typecheck og de berørte tests er grønne. Arbejdet folder sammen i turhovedet, mens svaret bliver stående.', { answer: true, terminal: true, chunks: 6, uneven: true })
await wait(2200)
const headH = await page.locator('.rv-gruppe-ydre').evaluate((e) => e.getBoundingClientRect().height)
check('hovedet folder arbejdet sammen til sidst', headH < 1, { headH })
const answerNode = await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e))

await event({ type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { input_tokens: 10, output_tokens: 200, cache_hit_tokens: 0, cache_miss_tokens: 0 } }, { type: 'message_stop' })
await wait(1800)
await stage('gemt')
await page.evaluate(() => window.codeLifecycle.saved()); await wait(300)
check('svaret bliver stående da turen gemmes', await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e)) === answerNode)

// Åbn hovedet igen — brugeren vil se arbejdet
await stage('aabn-hoved')
await page.locator('.rv-tur').click(); await wait(700)
check('hovedet kan åbnes igen efter folden', (await page.locator('.rv-gruppe-ydre').getAttribute('data-aaben')) === 'true')
await wait(1200)

await page.screenshot({ path: resolve(output, 'last-frame.png'), fullPage: true })
const measurements = await page.evaluate(() => { window.__life.stopped = true; return { frames: window.__life.frames, mutations: window.__life.mutations } })
check('ingen render-fejl', errors.length === 0, errors)
writeFileSync(resolve(output, 'frames.json'), JSON.stringify(measurements))
const report = { client, build, url, stages, checks, errors, frames: measurements.frames.length,
  mounts: measurements.mutations.filter((m) => m.kind === 'mount').length,
  unmounts: measurements.mutations.filter((m) => m.kind === 'unmount').length }
writeFileSync(resolve(output, 'report.json'), JSON.stringify(report, null, 2))
const video = page.video()
await context.close()
if (video) await video.saveAs(resolve(output, 'replay.webm'))
if (electron) await electron.close(); if (browser) await browser.close()
console.log(JSON.stringify(report, null, 2))
if (checks.some((c) => !c.ok)) process.exitCode = 1
