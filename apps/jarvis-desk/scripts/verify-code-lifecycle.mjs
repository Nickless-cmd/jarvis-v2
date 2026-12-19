/** Real Chromium/Electron DOM and computed-style measurements. See harness README.
 * Usage: node scripts/verify-code-lifecycle.mjs URL OUT [desk|pwa] [baseline]
 */
import { chromium, _electron } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
const [url = 'http://127.0.0.1:5198/src/harness/code-lifecycle.html', output = '/tmp/jarvis-code-lifecycle', client = 'pwa', baseline] = process.argv.slice(2)
mkdirSync(output, { recursive: true })
const errors = [], checks = [], scenarios = []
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
      id: id(e), round: e.dataset.roundId ?? e.querySelector('.rv-arbejdsdetaljer')?.textContent,
      state: e.dataset.roundState, mechanical: e.dataset.mechanicalComplete, ...visual(e),
      icon: e.querySelector('.rv-arbejdsikon') ? visual(e.querySelector('.rv-arbejdsikon')) : null,
      steps: e.querySelector('.rv-trin-ydre') ? visual(e.querySelector('.rv-trin-ydre')) : null,
      thoughts: [...e.querySelectorAll('[data-tanke]')].map((t) => ({ id: id(t), text: t.textContent, ...visual(t) })),
    }))
    const texts = [...document.querySelectorAll('.rv-mellem,.rv-svar-tekst')].map((e) => ({ id: id(e), text: e.textContent, ...visual(e) }))
    const groups = [...document.querySelectorAll('.rv-gruppe-ydre,.rv-sen-runde,.rv-code-hoved')].map((e) => ({ id: id(e), class: e.className, ...visual(e) }))
    window.__life.frames.push({ t: performance.now(), stage: window.__life.stage, rounds, texts, groups,
      answer: document.querySelector('.rv-svar-tekst p') ? { id: id(document.querySelector('.rv-svar-tekst p')), text: document.querySelector('.rv-svar-tekst p').textContent } : null })
    requestAnimationFrame(sample)
  }
  requestAnimationFrame(sample)
})
const check = (name, ok, evidence) => checks.push({ name, ok: !!ok, evidence })
const wait = (ms) => page.waitForTimeout(ms)
const stage = async (name) => { scenarios.push(name); await page.evaluate((name) => { window.__life.stage = name }, name) }
const event = async (...events) => page.evaluate((events) => { for (const e of events) window.codeLifecycle.event(e) }, events)
let index = 0, run = '', roundNo = 0, roundKey = ''
const reset = async (name, mode = 'code') => {
  await stage(name); index = 0; run = name; roundNo = 0; roundKey = ''
  await page.evaluate(({ name, mode }) => window.codeLifecycle.reset(name, mode), { name, mode }); await wait(40)
  await event({ type: 'message_start', message: { id: run, model: 'fixture', provider: 'ollama', lane: 'visible', session_id: 'fixture', usage: { input_tokens: 0, output_tokens: 0 } } })
}
/** Produktionens rundeidentitet: runtime mint'er `round_key` ved rundens fødsel og
 *  stempler den på hver blok (`visible_round_identity.round_key` + `sse_v2_events.py:105`).
 *  Uden den kan klienten kun udlede runder af tekst og optælling. */
const newRound = async () => {
  roundNo += 1
  roundKey = `${run}:round:${roundNo - 1}`
  await event({ type: 'system_event', kind: 'round_start', payload: { run_id: run, round_key: roundKey, round_index: roundNo - 1 } })
  return roundKey
}
const rk = () => (roundKey ? { round_key: roundKey } : {})
const thought = async (text) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'thinking', thinking: '', ...rk() } }, { type: 'content_block_delta', index: i, delta: { type: 'thinking_delta', thinking: text } }, { type: 'content_block_stop', index: i }); return i }
const tool = async (id) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'tool_use', id, name: 'bash', input: { command: `git status # ${id}` }, ...rk() } }); return i }
const result = async (id) => { const i = index++; await event({ type: 'content_block_start', index: i, content_block: { type: 'tool_result', tool_use_id: id, status: 'done', content: 'ok', ...rk() } }) }
const complete = async (ids) => event({ type: 'system_event', kind: 'round_complete', payload: { run_id: run, tool_use_ids: ids, ...rk() } })
const text = async (value, { answer = false, terminal = false, chunks = 1, uneven = false } = {}) => {
  const i = index++
  await event({ type: 'content_block_start', index: i, content_block: { type: 'text', text: '', phase: answer ? 'final_answer' : 'commentary', code_answer_protocol: 1, ...rk(), ...(answer ? { code_answer_start: true } : {}), ...(terminal ? { delivery: 'terminal' } : {}) } })
  if (answer) await event({ type: 'system_event', kind: 'code_answer_boundary', payload: { run_id: run, index: i } })
  const size = Math.ceil(value.length / chunks)
  for (let start = 0; start < value.length; start += size) {
    await event({ type: 'content_block_delta', index: i, delta: { type: 'text_delta', text: value.slice(start, start + size) } })
    if (chunks > 1) await wait(uneven ? [15, 120, 35, 180][start / size % 4] : 30)
  }
  await event({ type: 'content_block_stop', index: i })
}
const stop = async () => event({ type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { input_tokens: 10, output_tokens: 200, cache_hit_tokens: 0, cache_miss_tokens: 0 } }, { type: 'message_stop' })
const roundsData = () => page.evaluate(() => [...document.querySelectorAll('.rv-arbejdsrunde')].map((e) => ({ id: window.__life.id(e), roundId: e.dataset.roundId, state: e.dataset.roundState, mechanical: e.dataset.mechanicalComplete, h: e.getBoundingClientRect().height, icon: !!e.querySelector('.rv-arbejdsikon'), text: e.textContent })))
/** Tilstandsrækken en given node gennemløb i én stage — målt pr. frame, ikke gættet ud fra et tidspunkt. */
const stateSequence = (id, stageName) => page.evaluate(({ id, stageName }) => {
  const seq = []
  for (const f of window.__life.frames) {
    if (f.stage !== stageName) continue
    const r = f.rounds.find((x) => x.id === id)
    if (!r) continue
    if (seq[seq.length - 1] !== r.state) seq.push(r.state)
  }
  return seq
}, { id, stageName })

await reset('lifecycle')
await newRound()
await thought('THOUGHT-ONE belongs only to round one.')
await tool('one')
await wait(500)
const first = await roundsData()
await result('one'); await wait(100)
check('tool result retains visual round ownership', (await roundsData())[0]?.id === first[0]?.id)

// ── Kontrakt 1: mekanisk afslutning uden syntese bevarer den aktive rundelinje ──
await stage('mechanical-complete'); await complete(['one']); await wait(150)
const handoff = await roundsData()
check('mechanical completion without synthesis keeps the active round line',
  handoff.length === 1 && handoff[0]?.state === 'active' && handoff[0]?.mechanical === 'true' && handoff[0]?.icon === true, handoff)
await wait(700)
const holdt = await roundsData()
check('the active line is held by the lifecycle, not by a timer',
  holdt[0]?.state === 'active' && holdt[0]?.id === first[0]?.id && holdt[0]?.roundId === first[0]?.roundId, holdt)

// ── Kontrakt 2+3: syntesens begyndelse udløser overgangen, og identiteten bevares ──
await stage('synthesis-begins')
await newRound()
await text('SYNTHESIS-A remains between its actual rounds.', { chunks: 3 })
await page.waitForFunction(() => document.querySelector('.rv-arbejdsrunde')?.dataset.roundState === 'settled', null, { timeout: 8000 })
const transition = await stateSequence(first[0]?.id, 'synthesis-begins')
check('synthesis beginning hands the line over through settling',
  transition[0] === 'active' && transition.includes('settling') && transition[transition.length - 1] === 'settled', transition)
const afterHandoff = await roundsData()
check('round identity is preserved through the whole transition',
  afterHandoff[0]?.id === first[0]?.id && afterHandoff[0]?.roundId === first[0]?.roundId, { first: first[0], now: afterHandoff[0] })

// ── Kontrakt 4: historiske tankeblokke forbliver lukkede og har én ejer ──
await stage('next-thinking-owner')
await thought('THOUGHT-TWO belongs only to round two.')
// Pacingen af SYNTHESIS-A klipper `visible` ved tekstblokken, så den nye rundes
// tænkning er først i den viste liste når pacen har indhentet kilden.
await page.waitForFunction(() => document.querySelectorAll('.rv-arbejdsrunde').length === 2, null, { timeout: 8000 })
const beforeTool = await roundsData()
await tool('two'); await wait(120)
const afterTool = await roundsData()
check('thought-first round keeps its node when its tool arrives', beforeTool.length === 2 && afterTool[1]?.id === beforeTool[1]?.id, { beforeTool, afterTool })
const owners = await page.evaluate(() => [...document.querySelectorAll('.rv-arbejdsdetaljer')].map((e) => ({ text: e.textContent, hidden: e.hidden })))
check('historical thinking remains closed and has one owner', owners.length === 2 && owners[0].hidden && owners[1].hidden && !owners[1].text.includes('THOUGHT-ONE'), owners)

await result('two'); await complete(['two']); await wait(450)
await stage('second-synthesis')
await newRound()
await text('SYNTHESIS-B closes the second round.', { chunks: 3 }); await wait(750)
const synthesisNode = await page.locator('.rv-mellem').first().evaluate((e) => window.__life.id(e))
await thought('THOUGHT-THREE'); await tool('three'); await wait(450)
check('synthesis node survives the following work round', await page.locator('.rv-mellem').first().evaluate((e) => window.__life.id(e)) === synthesisNode)
await result('three'); await complete(['three'])
await stage('head-fold')
await newRound()
await text('FINAL-ANSWER stays mounted while the work folds into its head. '.repeat(3), { answer: true, terminal: true, chunks: 6, uneven: true })
await wait(2000)
check('main work has collapsed after its real transition', await page.locator('.rv-gruppe-ydre').evaluate((e) => e.getBoundingClientRect().height) < 1)
const answerNode = await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e))
await stop(); await wait(1800)
await stage('saved-handoff'); await page.evaluate(() => window.codeLifecycle.saved()); await wait(250)
check('live to saved retains answer paragraph', await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e)) === answerNode)
await page.locator('.rv-tur').click(); await wait(450)
check('manual history opening works', await page.locator('.rv-gruppe-ydre').getAttribute('data-aaben') === 'true')
await page.locator('.rv-arbejdsknap').first().click(); await wait(150)
check('manual old thinking remains available', await page.locator('.rv-arbejdsdetaljer').first().isVisible())
await page.locator('.rv-tur').click(); await wait(450)

// ── Kontrakt 5: en manglende syntese efterlader ikke en permanent aktiv rundelinje ──
await reset('missing-synthesis')
await newRound()
await thought('THOUGHT-WITHOUT-SYNTHESIS')
await tool('orphan'); await wait(300)
await result('orphan'); await complete(['orphan']); await wait(250)
const orphan = await roundsData()
check('a completed round without synthesis is still the active line', orphan.length === 1 && orphan[0]?.state === 'active', orphan)
await stage('turn-end'); await stop(); await wait(120)
const endState = await page.evaluate(() => ({
  rounds: [...document.querySelectorAll('.rv-arbejdsrunde')].map((e) => e.dataset.roundState),
  active: document.querySelectorAll('[data-aktiv-runde]').length,
}))
check('a missing synthesis does not leave a permanently active round line',
  endState.active === 0 && endState.rounds.length > 0 && endState.rounds.every((s) => s === 'settling' || s === 'settled'), endState)
await wait(700)
const endSettled = await page.evaluate(() => ({
  rounds: [...document.querySelectorAll('.rv-arbejdsrunde')].map((e) => e.dataset.roundState),
  active: document.querySelectorAll('[data-aktiv-runde]').length,
}))
check('the line settles after the turn ended without a synthesis', endSettled.active === 0 && endSettled.rounds.every((s) => s === 'settled'), endSettled)

await reset('parallel-tools')
await newRound()
await tool('parallel-a'); await tool('parallel-b'); await tool('parallel-c'); await wait(500)
const parallelBefore = await roundsData(); await result('parallel-a'); await wait(100); await result('parallel-b'); await result('parallel-c')
await complete(['parallel-a', 'parallel-b', 'parallel-c']); await wait(500)
check('parallel tool completion leaves one continuous round', (await roundsData()).length === 1 && (await roundsData())[0].id === parallelBefore[0].id)
await newRound(); await text('PARALLEL-SYNTHESIS', { chunks: 2 }); await wait(650)

await reset('late-rounds')
await text('ANSWER-A is already visible before later work.', { answer: true, chunks: 3 }); await wait(1000)
const lateAnswer = await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e))
for (let n = 0; n < 3; n++) {
  await newRound()
  await thought(`LATE-THOUGHT-${n}`); await tool(`late-${n}`); await wait(n === 1 ? 900 : 160)
  await result(`late-${n}`); await complete([`late-${n}`]); await text(`LATE-SYNTHESIS-${n}`, { chunks: 2, uneven: true }); await wait(500)
}
check('late rounds retain natural places before final collection', await page.locator('.rv-sen-runde').count() === 3 && (await page.locator('.rv-sen-runde').evaluateAll((es) => es.every((e) => e.getBoundingClientRect().height > 0))))
await stage('late-merge'); await stop(); await wait(2500)
check('late rounds collapse into head at the existing terminal gate', await page.locator('.rv-sen-runde').evaluateAll((es) => es.every((e) => e.getBoundingClientRect().height < 1)))
check('answer paragraph survives late merge', await page.locator('.rv-svar-tekst p').first().evaluate((e) => window.__life.id(e)) === lateAnswer)
await page.locator('.rv-tur').click(); await wait(500)
check('all late rounds reopen at their original places', await page.locator('.rv-sen-runde').evaluateAll((es) => es.every((e) => e.getBoundingClientRect().height > 0)))
await page.locator('.rv-tur').click(); await wait(450)

await reset('fast-backlog')
await newRound()
await tool('fast'); await result('fast'); await complete(['fast'])
await text('FAST-ANSWER '.repeat(100), { answer: true, terminal: true })
await stop(); await wait(100)
const backlog = await page.locator('.rv-svar').innerText()
check('server stop does not dump all paced text', backlog.length < 'FAST-ANSWER '.repeat(100).length, backlog.length)
await wait(4500)

await reset('interrupted-transition')
await newRound()
await tool('interrupt'); await wait(500); await result('interrupt'); await complete(['interrupt'])
await text('INTERRUPTED-ANSWER', { answer: true, terminal: true }); await wait(180)
await page.locator('.rv-tur').click(); await wait(500)
check('reopening cancels obsolete content retirement', await page.locator('.rv-gruppe-ydre').getAttribute('data-aaben') === 'true' && await page.locator('.rv-arbejdsrunde').count() > 0)
await page.locator('.rv-tur').click(); await wait(650)
check('content retires after the resumed close', await page.locator('.rv-gruppe-ydre').evaluate((e) => e.getBoundingClientRect().height < 1))

await page.emulateMedia({ reducedMotion: 'reduce' })
await reset('reduced-motion')
await newRound()
await thought('REDUCED-THOUGHT'); await tool('reduced'); await result('reduced'); await complete(['reduced'])
await text('REDUCED-ANSWER', { answer: true, terminal: true }); await stop(); await wait(1000)
check('reduced motion leaves no retained hidden work body', await page.locator('.rv-gruppe .rv-arbejdsrunde').count() === 0)
await page.emulateMedia({ reducedMotion: 'no-preference' })

// Negative controls mutate the actual rendered DOM. Each must trip the same
// DOM/computed-style observation used for its positive control.
await reset('negative-controls')
await text('CONTINUOUS-ANSWER', { answer: true }); await wait(1000)
await newRound()
await thought('HISTORICAL-CONTENT'); await tool('negative'); await wait(450)
const negatives = await page.evaluate(async () => {
  const root = document.querySelector('main'), round = document.querySelector('.rv-arbejdsrunde')
  const paragraph = document.querySelector('.rv-svar-tekst p')
  const frame = () => new Promise((r) => requestAnimationFrame(r))
  const before = { node: window.__life.id(paragraph), text: paragraph.textContent, h: root.getBoundingClientRect().height }
  const clone = round.cloneNode(true); round.after(clone)
  const duplicate = [...document.querySelectorAll('.rv-arbejdsrunde')].length > 1; clone.remove()
  paragraph.style.opacity = '0'; await frame()
  const blink = window.__life.visual(paragraph).opacity === 0; paragraph.style.opacity = ''
  const replacement = paragraph.cloneNode(true); paragraph.replaceWith(replacement)
  const remount = window.__life.id(replacement) !== before.node
  replacement.textContent = 'CONTINUOUS'; await frame()
  const continuity = !replacement.textContent.startsWith(before.text)
  replacement.textContent = before.text
  const details = round.querySelector('.rv-arbejdsdetaljer'); details.hidden = false
  const thought = details.querySelector('[data-tanke]')
  const resurrection = window.__life.visual(thought).visible > 0; details.hidden = true
  const height = root.getBoundingClientRect().height; round.style.height = '400px'; await frame()
  const jump = Math.abs(root.getBoundingClientRect().height - height) > 100; round.style.height = ''
  return { duplicate, blink, remount, continuity, resurrection, jump }
})
for (const [name, detected] of Object.entries(negatives)) check(`negative control detects ${name}`, detected)

await page.screenshot({ path: resolve(output, 'last-frame.png'), fullPage: true })
const measurements = await page.evaluate(() => { window.__life.stopped = true; return { frames: window.__life.frames, mutations: window.__life.mutations } })
check('no renderer errors', errors.length === 0, errors)
writeFileSync(resolve(output, 'frames.json'), JSON.stringify(measurements))
const report = { client, build, url, scenarios, checks, errors, frames: measurements.frames.length,
  mounts: measurements.mutations.filter((m) => m.kind === 'mount').length,
  unmounts: measurements.mutations.filter((m) => m.kind === 'unmount').length }
writeFileSync(resolve(output, 'report.json'), JSON.stringify(report, null, 2))
const video = page.video()
await context.close()
// Playwright only finalises the recording once the context is closed, and
// browser.close() would take the video object with it. Save between the two.
if (video) await video.saveAs(resolve(output, 'replay.webm'))
if (electron) await electron.close(); if (browser) await browser.close()
console.log(JSON.stringify(report, null, 2))
if (!baseline && checks.some((c) => !c.ok)) process.exitCode = 1
