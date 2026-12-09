/**
 * MÅLE-HARNESS (BASELINE) — den samlede visuelle sekvens gennem PRODUKTIONSVEJEN.
 *
 * Den registrerer oplevelsen. Den erklærer den ikke korrekt: der er ingen assertions og
 * ingen exit-kode der afhænger af resultatet. Ny kode skal sammenlignes med en baseline
 * optaget på en kendt commit, ikke bestå en tærskel.
 *
 * Intet her simulerer en ønsket løsning. Vejen er den samme som i `CodeView`:
 *
 *   rigtige v2-SSE-events → `streamReducer` → `liveBlokke` → `MessageRow presentation="code"`
 *
 * Eventrækkefølgen er serverens (`visible_capability_round.py`): working_step →
 * tool_result → `round_complete` → (modelkald) → syntese-deltas → næste tool_use.
 * Intet felt på blokkene sættes af harnessen; alt kommer fra reduceren.
 *
 * To kilder på ÉN monoton akse (`performance.now()`):
 *   1. `log`    — hvert event i det øjeblik det afleveres til reduceren, plus milepæle
 *   2. `frames` — DOM pr. requestAnimationFrame: identitet, opacity, højde, y, scroll,
 *                 synlig (klippet) højde og overlap mellem rækker
 * `paceFrames` er tom på main: pacer-telemetri (`CodePaceObserver`) findes kun på
 * Soft-branchen. Pacerens adfærd aflæses derfor af DOM'en (tegn pr. frame).
 *
 * `?pace=code|chat` vælger pacing-laget (`PACE_MODE_KEY`; «Jævn tekststrøm» = chat).
 * `?h=` er scroll-containerens højde, `?hist=` en historik-afstandsholder over turen —
 * Chromiums scroll-anker er slået fra ved scrollTop 0, så uden historik måles ingen scroll.
 *
 * Kør via `kontinuitet.kor.mjs`; analysér med `kontinuitet.analyse.mjs` / `kontinuitet.rytme.mjs`.
 * Begrænsninger står i `docs/audits/2026-12-01-code-kontinuitet-baseline.md`.
 */
import { useEffect, useReducer, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/liveness.css'
import '../styles/raekkevisning.css'
import '../styles/chat-reading.css'
import '../styles/transcript-ydelse.css'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import { RAEKKE_KEY } from '../lib/visningsPref'
import { PACE_MODE_KEY } from '../lib/streamPacing'
import { initialStreamState, liveBlokke, streamReducer } from '../lib/streamReducer'
import type { StreamEvent } from '../lib/sseProtocol'

const q = new URLSearchParams(location.search)
const PACE = q.get('pace') === 'chat' ? 'chat' : 'code'
// `?pace=h80` er Code Mode med H 80 %-uret — kun under `vite.proeve.config.ts` (se pacer-isolation/usePacedBlocksProeve.ts).
const VARIANT = q.get('pace') === 'h80' ? 'h80' : q.get('pace') === 'ingen' ? 'ingen' : PACE
localStorage.setItem(RAEKKE_KEY, '1')
localStorage.setItem(PACE_MODE_KEY, PACE)

type W = Window & Record<string, any>
const w = window as unknown as W
w.__log = [] as any[]
w.__pace = [] as any[]
w.__frames = [] as any[]
const log = (name: string, extra: Record<string, unknown> = {}) =>
  w.__log.push({ t: performance.now(), name, ...extra })

// ───────────────────────── DOM-sampler ─────────────────────────
const ids = new WeakMap<Element, number>()
let nextId = 1
const idOf = (el: Element) => { let i = ids.get(el); if (!i) { i = nextId++; ids.set(el, i) } return i }
function opac(el: Element): number {
  let o = 1
  for (let n: Element | null = el; n && n !== document.body; n = n.parentElement) {
    const cs = getComputedStyle(n)
    if (cs.display === 'none' || cs.visibility === 'hidden') return 0
    o *= parseFloat(cs.opacity)
  }
  return Math.round(o * 1000) / 1000
}
/** Et elements EGEN opacity (ikke forfædres) — bruges til at måle ordanimationen og ikon/ur-afviklingen. */
function egenOpac(el: Element | null): number | null {
  return el ? parseFloat(getComputedStyle(el).opacity) : null
}
const r1 = (n: number) => Math.round(n * 10) / 10
/** Den del af elementet der faktisk er synlig: klippet af overflow-forfædre op til (ikke med) #scroll. */
function synligRect(el: Element): { top: number; bottom: number } {
  const r = el.getBoundingClientRect()
  let top = r.top, bottom = r.bottom
  for (let n = el.parentElement; n && n.id !== 'scroll'; n = n.parentElement) {
    const cs = getComputedStyle(n)
    if (cs.overflowY !== 'visible' || cs.overflow !== 'visible') {
      const pr = n.getBoundingClientRect()
      top = Math.max(top, pr.top); bottom = Math.min(bottom, pr.bottom)
    }
  }
  return { top, bottom: Math.max(top, bottom) }
}
/** TEGN DER FAKTISK KAN SES (Bjørn 9/12-2026).
 *
 * «En pacer, der producerer 142–151 tegn/s, beviser ikke alene, at brugeren
 * ser tegnene, hvis deres container samtidig kollapser til 0 px.»
 *
 * Derfor tælles ikke `textContent.length` men de ORD-elementer hvis egen
 * geometri ligger inde i den klippede synlige region, og hvis opacity-kæde
 * gennem alle forfædre er over tærsklen. Et ord inde i en fold med
 * `grid-template-rows: 0fr` har stadig o=1 og h>0 — det er FORFADEREN der
 * klipper det væk, og `synligRect` regner netop det ud.
 */
function synligeTegn(el: Element): number {
  const ord = Array.from(el.querySelectorAll('jarvis-stream-word, .streaming-word-tail'))
  if (ord.length === 0) {
    if (opac(el) <= 0.05) return 0
    const r = el.getBoundingClientRect()
    const v = synligRect(el)
    return r.height > 0 && v.bottom - v.top > 0.5 ? (el.textContent ?? '').trim().length : 0
  }
  let n = 0
  for (const o of ord) {
    const t = (o.textContent ?? '').trim()
    if (!t) continue
    if (opac(o) <= 0.05) continue
    const v = synligRect(o)
    if (v.bottom - v.top <= 0.5) continue
    n += t.length
  }
  return n
}

function snap() {
  const scroll = document.getElementById('scroll')!
  const sr = scroll.getBoundingClientRect()
  const rel = (r: DOMRect, el?: Element) => {
    const v = el ? synligRect(el) : { top: r.top, bottom: r.bottom }
    return { y: r1(r.top - sr.top + scroll.scrollTop), h: r1(r.height), vy: r1(v.top - sr.top + scroll.scrollTop), vh: r1(v.bottom - v.top) }
  }
  const items: any[] = []
  document.querySelectorAll('.rv-arbejdsrunde').forEach((el) => {
    const wrap = (el.closest('.rv-sen-runde') ?? el) as Element
    const lab = (el.querySelector('.rv-arbejdsindhold')?.textContent ?? '').replace(/\s+/g, ' ').trim()
    items.push({
      k: 'runde', id: idOf(el), wid: idOf(wrap), rid: el.getAttribute('data-round-id'), key: (wrap as HTMLElement).dataset?.noegle ?? null,
      gruppe: (el.closest('[data-gruppe]') as HTMLElement | null)?.dataset.gruppe ?? null,
      lab: lab.slice(0, 40), aktiv: el.hasAttribute('data-aktiv-runde'), state: el.getAttribute('data-round-state'), mekFaerdig: el.hasAttribute('data-mechanical-complete'), skjult: el.hasAttribute('data-pacing-skjult'),
      koerer: !!el.querySelector('[data-koerer]'), shimmer: !!el.querySelector('.shimmer'),
      trin: el.querySelectorAll('.rv-trinRaekke').length, iFold: !!el.closest('.rv-gruppe-ydre'),
      o: opac(el), oWrap: opac(wrap), ikonO: egenOpac(el.querySelector('.rv-arbejdsikon')), urO: egenOpac(el.querySelector('.rv-rundeur')), ...rel(wrap.getBoundingClientRect(), wrap),
    })
  })
  document.querySelectorAll('.rv-mellem, .rv-svar-tekst').forEach((el) => {
    const t = (el.textContent ?? '').replace(/\s+/g, ' ').trim()
    items.push({
      k: el.matches('.rv-mellem') ? 'syntese' : 'svar', id: idOf(el), lab: t.slice(0, 14), len: t.length,
      synligt: synligeTegn(el),
      gruppe: (el.closest('[data-gruppe]') as HTMLElement | null)?.dataset.gruppe ?? null,
      iFold: !!el.closest('.rv-gruppe-ydre'), o: opac(el), tail: el.querySelectorAll('.streaming-word-tail').length, ord: el.querySelectorAll('jarvis-stream-word').length, foersteOrdO: egenOpac(el.querySelector('.streaming-word-tail') ?? el.querySelector('jarvis-stream-word')), ...rel(el.getBoundingClientRect(), el),
    })
  })
  const head = document.querySelector('.rv-tur') as HTMLElement | null
  const gr = document.querySelector('.rv-gruppe-ydre') as HTMLElement | null
  const svar = document.querySelector('.rv-svar') as HTMLElement | null
  // Dobbelteksponering: to synlige rækker hvis lodrette udstrækning overlapper uden at den ene
  // indeholder den anden. Kun rækker med reel opacity og højde tælles.
  const vis = items.filter((i) => i.o > 0.15 && i.vh > 4).map((i) => ({ ...i, y: i.vy, h: i.vh }))
  let overlap = 0
  let par: string | null = null
  for (let a = 0; a < vis.length; a++) for (let b = a + 1; b < vis.length; b++) {
    const A = vis[a], B = vis[b]
    const ix = Math.min(A.y + A.h, B.y + B.h) - Math.max(A.y, B.y)
    if (ix > 6 && ix < Math.min(A.h, B.h) - 2) { overlap++; par ??= `${A.k}:${A.lab}|${B.k}:${B.lab}` }
  }
  return {
    t: performance.now(),
    head: head ? { exp: head.getAttribute('aria-expanded'), o: opac(head), txt: (head.textContent ?? '').replace(/\s+/g, ' ').slice(0, 30), ...rel(head.getBoundingClientRect()) } : null,
    gruppe: gr ? { o: opac(gr), ...rel(gr.getBoundingClientRect()), inert: gr.hasAttribute('inert') } : null,
    svarH: svar ? r1(svar.getBoundingClientRect().height) : 0,
    venter: !!document.querySelector('.rv-modelventer'),
    // Overdragelsen observeret i DOM'en — ikke i callbacken (Bjørn 9/12-2026).
    // `onAnswerPaced` er pacerens ur; disse to felter er hvad brugeren faktisk
    // har på skærmen. Begivenhed 8 er den frame hvor `persisteret` bliver sand.
    live: !!document.querySelector('[data-live]'),
    persisteret: !!document.querySelector('[data-persisteret]'),
    scroll: { top: r1(scroll.scrollTop), h: scroll.scrollHeight, c: scroll.clientHeight },
    items, overlap, par,
  }
}
let samplerOn = false
function sampler() {
  if (!samplerOn) return
  w.__frames.push(snap())
  requestAnimationFrame(sampler)
}
w.__start = () => { samplerOn = true; w.__t0 = performance.now(); requestAnimationFrame(sampler) }
w.__stop = () => { samplerOn = false }
w.__dump = () => ({ pace: VARIANT, t0: w.__t0, log: w.__log, paceFrames: w.__pace, frames: w.__frames })

// ───────────────────────── Produktions-række ─────────────────────────
function Harness() {
  const [stream, dispatch] = useReducer(streamReducer, undefined, initialStreamState)
  const [elapsed, setElapsed] = useReducer((_: number, v: number) => v, 0)
  const startedAt = useRef(0)
  // Overdragelsen: den levende række erstattes af en persisteret, som i appen.
  // `frosset` er blokkene som de så ud i overdragelsesøjeblikket — den
  // persisterede besked er en frossen kopi, ikke den levende strøm.
  const [overdraget, setOverdraget] = useState(false)
  const frosset = useRef<ReturnType<typeof liveBlokke> | null>(null)
  // Samme 500 ms-ur som `StreamContext` — det styrer hvor ofte rækken re-renderes.
  useEffect(() => {
    if (stream.status !== 'working') return
    if (!startedAt.current) startedAt.current = Date.now()
    const id = setInterval(() => setElapsed(Date.now() - startedAt.current), 500)
    return () => clearInterval(id)
  }, [stream.status])
  // Som i appen: der er historik over turen, og man står i bund når den begynder.
  useEffect(() => { const sc = document.getElementById('scroll')!; sc.scrollTop = sc.scrollHeight }, [])
  w.__send = (ev: StreamEvent, mark?: string) => {
    const kind = ev.type === 'system_event' ? `system:${ev.kind}` : ev.type
    log('sse', { kind, mark: mark ?? null, ...(ev.type === 'content_block_start' ? { idx: ev.index, bt: ev.content_block.type } : {}) })
    dispatch(ev)
  }
  w.__mark = (name: string, extra?: Record<string, unknown>) => log('mark', { mark: name, ...extra })
  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
        <div id="scroll" className="transcript" style={{ height: Number(q.get('h') ?? 720), width: 760, overflowY: 'auto', display: 'flex', flexDirection: 'column', padding: 16 }}>
          <div data-historik style={{ flex: 'none', height: Number(q.get('hist') ?? 0) }} />
          {/* TO RENDERVEJE, SOM I APPEN (Bjørn 9/12-2026).
              Før stod her ÉN `MessageRow` for den levende tur. Så kunne
              begivenhed 7 (paceren melder færdig) og begivenhed 8 (den levende
              besked overdrages til den persisterede) ikke måles hver for sig —
              de var bogstaveligt talt det samme kald.

              Nu erstattes den levende række af en persisteret række ved
              overdragelsen, præcis som `ChatView` gør det. Begivenhed 7 er
              callbacken; begivenhed 8 er den FRAME hvor den persisterede række
              faktisk står i DOM'en og den levende er væk. To ure. */}
          {stream.status !== 'idle' && !overdraget && (
            <div data-live>
              <MessageRow presentation="code" role="assistant" blocks={liveBlokke(stream)} density="compact"
                streaming={stream.status === 'working'} finalAnswerStarted={stream.finalAnswerStarted || stream.svarLaast}
                arbejdeEfterSvar={stream.arbejdeEfterSvar} rundeEtiketter={stream.rundeEtiketter} tankeResumeer={stream.tankeResumeer}
                config={{ apiBaseUrl: '', authToken: null } as any}
                runId={stream.activeRunId} turId={stream.turId} workingStep={stream.workingStep} workingStepRunde={stream.workingStepRunde}
                onAnswerPaced={() => {
                  log('mark', { mark: 'onAnswerPaced' })
                  frosset.current = liveBlokke(stream)
                  setOverdraget(true)
                }}
                elapsedMs={elapsed} tokens={stream.usage.output} />
            </div>
          )}
          {overdraget && frosset.current && (
            <div data-persisteret>
              <MessageRow presentation="code" role="assistant" blocks={frosset.current} density="compact"
                streaming={false} finalAnswerStarted
                rundeEtiketter={stream.rundeEtiketter} tankeResumeer={stream.tankeResumeer}
                config={{ apiBaseUrl: '', authToken: null } as any}
                runId={stream.activeRunId} elapsedMs={elapsed} tokens={stream.usage.output} />
            </div>
          )}
          <div className="bund-anker" aria-hidden="true" />
        </div>
    </SettingsProvider>
  )
}
createRoot(document.getElementById('root')!).render(<Harness />)

// ───────────────────────── Driver: realistiske ture ─────────────────────────
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
let seed = 7
const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }
const ORD = 'agenten læser filen og retter fejlen i den fælles model, så målingen kan sammenlignes mellem kørslerne uden at pacen ændrer sig undervejs'.split(' ')
const ordListe = (n: number) => Array.from({ length: n }, (_, i) => ORD[(i * 7 + Math.floor(rnd() * 5)) % ORD.length])
const RUN = 'maal-run'
let idx = 0
const S = (ev: StreamEvent, mark?: string) => w.__send(ev, mark)
const sys = (kind: string, payload: Record<string, unknown>, mark?: string) =>
  S({ type: 'system_event', kind, payload: { run_id: RUN, ...payload } } as StreamEvent, mark)

interface RundeSpec { tool: string; toolMs: number; latencyMs: number; synOrd: number; pakOrd: number; pakMs: number }
interface Spec { navn: string; runder: RundeSpec[]; finaleLatencyMs: number; finaleOrd: number; pakOrd: number; pakMs: number }

async function tekstBlok(ord: number, pakOrd: number, pakMs: number, start: Record<string, unknown>, label: string) {
  const i = idx++
  const words = ordListe(ord)
  S({ type: 'content_block_start', index: i, content_block: { type: 'text', text: '', ...start } } as StreamEvent, `${label}:blok-start`)
  for (let p = 0; p < words.length; p += pakOrd) {
    const chunk = words.slice(p, p + pakOrd).join(' ') + (p + pakOrd < words.length ? ' ' : '.')
    S({ type: 'content_block_delta', index: i, delta: { type: 'text_delta', text: chunk } } as StreamEvent, p === 0 ? `${label}:foerste-delta` : undefined)
    if (p + pakOrd < words.length) await sleep(pakMs)
  }
  S({ type: 'content_block_stop', index: i } as StreamEvent, `${label}:sidste-delta`)
  return i
}

w.__run = async (spec: Spec) => {
  idx = 0; seed = 7
  w.__start()
  log('mark', { mark: 'tur-start', spec: spec.navn })
  S({ type: 'system_event', kind: 'client_turn_start', payload: {} } as StreamEvent)
  S({ type: 'message_start', message: { id: RUN, model: 'm', provider: 'p', lane: 'visible', session_id: 's', origin: '', usage: { input_tokens: 0, output_tokens: 0 } } } as StreamEvent)
  sys('run', { status: 'started' })
  await sleep(600)
  for (let r = 0; r < spec.runder.length; r++) {
    const R = spec.runder[r]!
    const tid = `${RUN}:capability:${r}`
    const i = idx++
    S({ type: 'content_block_start', index: i, content_block: { type: 'tool_use', id: tid, name: R.tool, input: {} } } as StreamEvent, `R${r}:tool-start`)
    S({ type: 'content_block_delta', index: i, delta: { type: 'input_json_delta', partial_json: `{"command":"echo ${r}"}` } } as StreamEvent)
    S({ type: 'content_block_stop', index: i } as StreamEvent)
    sys('working_step', { tool_id: tid, status: 'running', action: R.tool, detail: `Kører ${R.tool} ${r}`, er_vaerktoej: true })
    await sleep(R.toolMs)
    sys('working_step', { tool_id: tid, status: 'done', action: R.tool }, `R${r}:tool-faerdig`)
    sys('tool_result', { tool_use_id: tid, status: 'completed', result: 'ok' })
    sys('round_complete', { round_id: tid, tool_use_ids: [tid] }, `R${r}:round_complete`)
    await sleep(R.latencyMs)
    await tekstBlok(R.synOrd, R.pakOrd, R.pakMs, { phase: 'commentary', code_answer_protocol: 1 }, `S${r}`)
    await sleep(300 + rnd() * 700)
  }
  await sleep(spec.finaleLatencyMs)
  sys('final_answer_start', {}, 'finale:final_answer_start')
  await tekstBlok(spec.finaleOrd, spec.pakOrd, spec.pakMs,
    { phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true, delivery: 'terminal' }, 'FINALE')
  S({ type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { input_tokens: 10, output_tokens: 400, cache_hit_tokens: 0, cache_miss_tokens: 0 } } as StreamEvent)
  S({ type: 'message_stop' } as StreamEvent, 'message_stop')
  // Vent til pacingen har meldt færdig (højst 40 s), derefter 1,5 s til foldet er landet. Før ventede driveren fast 4 s,
  // og en tur med efterslæb blev så klippet midt i fremvisningen.
  const tM = performance.now()
  while (!w.__log.some((l: any) => l.mark === 'onAnswerPaced') && performance.now() - tM < 40000) await sleep(100)
  await sleep(1500)
  w.__stop()
  return 'klar'
}

// ───────────────────────── Script-driver: eksplicitte hændelsesforløb (rundelivscyklus-måling) ─────────────────────────
/** Ét trin i et script. `tool` kører hele kaldets livscyklus (start → færdig → tool_result → round_complete, medmindre `uden` er sat). */
type Steg =
  | { sleep: number }
  | { mark: string }
  | { text: { ord: number; pakOrd: number; pakMs: number } }
  | { thinking: { ms: number; delta: number; pakMs: number; navn?: string } }
  | { tool: { toolMs: number; navn?: string; uden?: 'round_complete' } }
  | { final: { ord: number; pakOrd: number; pakMs: number } }
w.__spil = async (script: Steg[]) => {
  idx = 0; seed = 7
  // `?rk=1`: autoritativ rundeidentitet som serveren nu sender den — `round_start` ved fødslen og `round_key` på hver blok.
  // Uden: den gamle strøm (ingen identitet), så de to kan måles mod hinanden.
  const rk = q.get('rk') === '1'
  let rundeNr = 0
  const nøgle = () => `${RUN}:round:${rundeNr}`
  const stempel = (cb: Record<string, unknown>) => (rk ? { ...cb, round_key: nøgle() } : cb)
  const fødsel = () => { if (rk) sys('round_start', { round_key: nøgle(), round_index: rundeNr }, `runde${rundeNr}:foedsel`) }
  w.__start()
  log('mark', { mark: 'tur-start' })
  S({ type: 'system_event', kind: 'client_turn_start', payload: {} } as StreamEvent)
  S({ type: 'message_start', message: { id: RUN, model: 'm', provider: 'p', lane: 'visible', session_id: 's', origin: '', usage: { input_tokens: 0, output_tokens: 0 } } } as StreamEvent)
  sys('run', { status: 'started' })
  fødsel()
  await sleep(600)
  let r = 0, t = 0, syn = 0
  for (const st of script) {
    if ('sleep' in st) await sleep(st.sleep)
    else if ('mark' in st) log('mark', { mark: st.mark })
    else if ('text' in st) await tekstBlok(st.text.ord, st.text.pakOrd, st.text.pakMs, stempel({ phase: 'commentary', code_answer_protocol: 1 }), `S${syn++}`)
    else if ('thinking' in st) {
      const i = idx++, navn = st.thinking.navn ?? `T${t++}`
      S({ type: 'content_block_start', index: i, content_block: stempel({ type: 'thinking', thinking: '' }) } as StreamEvent, `${navn}:tanke-start`)
      const n = Math.max(1, Math.round(st.thinking.ms / st.thinking.pakMs))
      for (let k = 0; k < n; k++) {
        S({ type: 'content_block_delta', index: i, delta: { type: 'thinking_delta', thinking: ordListe(st.thinking.delta).join(' ') + ' ' } } as StreamEvent)
        await sleep(st.thinking.pakMs)
      }
      S({ type: 'content_block_stop', index: i } as StreamEvent, `${navn}:tanke-slut`)
    } else if ('tool' in st) {
      const navn = st.tool.navn ?? `R${r}`, tid = `${RUN}:capability:${r}`, i = idx++
      S({ type: 'content_block_start', index: i, content_block: stempel({ type: 'tool_use', id: tid, name: 'bash', input: {} }) } as StreamEvent, `${navn}:tool-start`)
      S({ type: 'content_block_delta', index: i, delta: { type: 'input_json_delta', partial_json: `{"command":"echo ${r}"}` } } as StreamEvent)
      S({ type: 'content_block_stop', index: i } as StreamEvent)
      sys('working_step', { tool_id: tid, status: 'running', action: 'bash', detail: `Kører bash ${r}`, er_vaerktoej: true })
      await sleep(st.tool.toolMs)
      sys('working_step', { tool_id: tid, status: 'done', action: 'bash' }, `${navn}:tool-faerdig`)
      sys('tool_result', { tool_use_id: tid, status: 'completed', result: 'ok' })
      if (st.tool.uden !== 'round_complete') sys('round_complete', { round_id: tid, tool_use_ids: [tid], ...(rk ? { round_key: nøgle() } : {}) }, `${navn}:round_complete`)
      r++
      rundeNr++ // næste modelkald = næste runde
      fødsel()
    } else if ('final' in st) {
      await sleep(0)
      sys('final_answer_start', {}, 'finale:final_answer_start')
      await tekstBlok(st.final.ord, st.final.pakOrd, st.final.pakMs, stempel({ phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true, delivery: 'terminal' }), 'FINALE')
    }
  }
  S({ type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { input_tokens: 10, output_tokens: 400, cache_hit_tokens: 0, cache_miss_tokens: 0 } } as StreamEvent)
  S({ type: 'message_stop' } as StreamEvent, 'message_stop')
  const tM = performance.now()
  while (!w.__log.some((l: any) => l.mark === 'onAnswerPaced') && performance.now() - tM < 60000) await sleep(100)
  await sleep(1500)
  w.__stop()
  return 'klar'
}
