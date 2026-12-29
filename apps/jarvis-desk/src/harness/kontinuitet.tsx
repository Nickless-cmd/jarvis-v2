/**
 * MÅLE-HARNESS (BASELINE) — den samlede visuelle sekvens gennem PRODUKTIONSVEJEN.
 *
 * Den registrerer oplevelsen. Den erklærer den ikke korrekt: der er ingen assertions og
 * ingen exit-kode der afhænger af resultatet. Ny kode skal sammenlignes med en baseline
 * optaget på en kendt commit, ikke bestå en tærskel.
 *
 * Intet her simulerer en ønsket løsning. Vejen er den samme som i `CodeView`:
 *
 *   rigtige v2-SSE-events → `streamReducer` → `liveBlokke` / `liveChatBlokke` → `MessageRow presentation={VIEW}`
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
 * `?view=chat|code` vælger selve præsentationen. Standard er fortsat code.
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
import { PACE_MODE_KEY } from '../lib/streamPacing'
import { initialStreamState, liveBlokke, liveChatBlokke, streamReducer } from '../lib/streamReducer'
import { deriveChatFlow } from '../lib/chatFlowModel'
import { withoutPauseAsk } from '../lib/pauseAsk'
import { erLevendeTransport, svarPacingGate } from '../lib/svarPacing'
import { normaliseretTekst } from '../lib/transcriptFilter'
import type { StreamEvent } from '../lib/sseProtocol'

const q = new URLSearchParams(location.search)
const VIEW = q.get('view') === 'chat' ? 'chat' : 'code'
const PACE = q.get('pace') === 'chat' ? 'chat' : 'code'
// `?pace=h80` er Code Mode med H 80 %-uret — kun under `vite.proeve.config.ts` (se pacer-isolation/usePacedBlocksProeve.ts).
const VARIANT = q.get('pace') === 'h80' ? 'h80' : q.get('pace') === 'ingen' ? 'ingen' : PACE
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
      k: 'runde', id: idOf(el), wid: idOf(wrap), rid: el.getAttribute('data-round-id'), akt: el.getAttribute('data-runtime-aktivitet'), esyn: el.getAttribute('data-efterfoelger-synlig'), efind: el.getAttribute('data-efterfoelger-findes'), key: (wrap as HTMLElement).dataset?.noegle ?? null,
      lab: lab.slice(0, 40), aktiv: el.hasAttribute('data-aktiv-runde'), state: el.getAttribute('data-round-state'), mekFaerdig: el.hasAttribute('data-mechanical-complete'), skjult: el.hasAttribute('data-pacing-skjult'),
      koerer: !!el.querySelector('[data-koerer]'), shimmer: !!el.querySelector('.shimmer'),
      trin: el.querySelectorAll('.rv-trinRaekke').length, iFold: !!el.closest('.rv-gruppe-ydre'),
      o: opac(el), oWrap: opac(wrap), ...rel(wrap.getBoundingClientRect(), wrap),
    })
  })
  document.querySelectorAll('.rv-mellem, .rv-svar-tekst').forEach((el) => {
    const t = (el.textContent ?? '').replace(/\s+/g, ' ').trim()
    items.push({
      k: el.matches('.rv-mellem') ? 'syntese' : 'svar', id: idOf(el), lab: t.slice(0, 14), len: t.length,
      iFold: !!el.closest('.rv-gruppe-ydre'), o: opac(el), tail: el.querySelectorAll('.streaming-word-tail').length, ord: el.querySelectorAll('jarvis-stream-word').length, ...rel(el.getBoundingClientRect(), el),
    })
  })
  const head = document.querySelector('.rv-tur') as HTMLElement | null
  const gr = document.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre') as HTMLElement | null
  const expanded = gr?.getAttribute('data-aaben') ?? head?.getAttribute('aria-expanded') ?? null
  const svar = document.querySelector('.chat-flow-answer, .rv-svar') as HTMLElement | null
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
    // Et skjult hoved kan være monteret under arbejdet. Manglende gruppe
    // betyder ikke, at den er foldet. Mål de to signaler hver for sig.
    headOpen: expanded === null ? null : expanded === 'true',
    headVisible: !!head && !head.hidden && head.getBoundingClientRect().height > 0 && opac(head) > 0,
    answerChars: document.querySelector('.chat-flow-answer-text, .rv-svar-tekst')?.textContent?.trim().length ?? 0,
    head: head ? { exp: head.getAttribute('aria-expanded'), o: opac(head), txt: (head.textContent ?? '').replace(/\s+/g, ' ').slice(0, 30), ...rel(head.getBoundingClientRect()) } : null,
    gruppe: gr ? { o: opac(gr), ...rel(gr.getBoundingClientRect()), inert: gr.hasAttribute('inert') } : null,
    svarH: svar ? r1(svar.getBoundingClientRect().height) : 0,
    venter: !!document.querySelector('.rv-modelventer'),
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
w.__dump = () => ({ view: VIEW, pace: VARIANT, t0: w.__t0, log: w.__log, paceFrames: w.__pace, frames: w.__frames })

// ───────────────────────── Produktions-række ─────────────────────────
function Harness() {
  const [stream, dispatch] = useReducer(streamReducer, undefined, initialStreamState)
  // ChatView vælger selv slutpacingen. MessageRow har kun et automatisk
  // fallback for Code, så Chat ville ellers løbe ud på målingens tidsgrænse.
  const [pacedAnswerRunId, setPacedAnswerRunId] = useState<string | null>(null)
  const blocks = VIEW === 'chat' ? liveChatBlokke(stream) : liveBlokke(stream)
  const chatPacing = VIEW === 'chat' ? svarPacingGate({
    status: stream.status,
    activeRunId: stream.activeRunId,
    pacedAnswerRunId,
    finalAnswerStarted: stream.finalAnswerStarted,
    levendeTekst: normaliseretTekst(blocks),
    harSlutblok: deriveChatFlow({
      blocks, status: stream.status, workingStep: stream.workingStep, rundeEtiketter: stream.rundeEtiketter,
      tankeResumeer: stream.tankeResumeer, finalAnswerStarted: stream.finalAnswerStarted,
    }).finalBlocks.some((b) => b.type === 'text' && b.text.length > 0),
  }).afslutterSvarPacing : undefined
  const [elapsed, setElapsed] = useReducer((_: number, v: number) => v, 0)
  const startedAt = useRef(0)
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
    log('sse', {
      kind, mark: mark ?? null,
      ...(ev.type === 'message_start' ? { runId: ev.message.id } : {}),
      ...(ev.type === 'content_block_start' ? {
        idx: ev.index, bt: ev.content_block.type,
        answerBoundary: ev.content_block.type === 'text' && ev.content_block.code_answer_start === true,
      } : {}),
    })
    dispatch(ev)
  }
  w.__mark = (name: string, extra?: Record<string, unknown>) => log('mark', { mark: name, ...extra })
  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
        <div id="scroll" className="transcript" style={{ height: Number(q.get('h') ?? 720), width: 760, overflowY: 'auto', display: 'flex', flexDirection: 'column', padding: 16 }}>
          <div data-historik style={{ flex: 'none', height: Number(q.get('hist') ?? 0) }} />
          {stream.status !== 'idle' && (
            <MessageRow presentation={VIEW} role="assistant" blocks={VIEW === 'chat' ? withoutPauseAsk(blocks) : blocks} density="compact"
              status={VIEW === 'chat' ? stream.status : undefined} paceFinalAnswer={chatPacing}
              streaming={VIEW === 'chat' ? erLevendeTransport(stream.status) : stream.status === 'working'} finalAnswerStarted={stream.finalAnswerStarted || stream.svarLaast}
              arbejdeEfterSvar={stream.arbejdeEfterSvar} rundeEtiketter={stream.rundeEtiketter} tankeResumeer={stream.tankeResumeer}
              config={{ apiBaseUrl: '', authToken: null } as any}
              runId={stream.activeRunId} turId={stream.turId} workingStep={stream.workingStep} workingStepRunde={stream.workingStepRunde}
              onAnswerPaced={() => {
                if (VIEW === 'chat') setPacedAnswerRunId(stream.activeRunId)
                log('mark', { mark: 'onAnswerPaced' })
              }}
              elapsedMs={elapsed} tokens={stream.usage.output} />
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
// Visuel prøve (`?laes=1`): sammenhængende, læsbar dansk i stedet for ordsalat, så læserytmen kan vurderes. Fortsætter hvor forrige tekst slap.
const LAES = ('Jeg har læst filen og fundet årsagen: værdien bliver sat før modellen er klar. Nu retter jeg kontrakten i den fælles model og kører testen igen. '
  + 'Testen fejlede på den ældste gren, så jeg ser på hvad funktionen faktisk returnerer. Det ligner en kapløbstilstand mellem to opdateringer, ikke en fejl i selve beregningen. '
  + 'Jeg samler først de berørte filer og måler bagefter, så vi ikke gætter. Fundet: kaldet sker to gange, og den anden gang overskriver den første. '
  + 'Rettelsen er lille: jeg flytter kaldet til efter initialiseringen og beholder resten uændret. Nu kører jeg hele suiten, fordi ændringen kan ramme flere moduler end de tre jeg rørte. '
  + 'Resultatet matcher det forventede, og de to ældre fejl er uafhængige af denne ændring. Jeg tjekker lige om samme mønster findes i nabofilen, før jeg går videre til næste trin. '
  + 'Der er ingen andre kaldere, så ændringen er lokal. Testen jeg skrev først fejler som forventet, så jeg ved at den faktisk måler fejlen. '
  + 'Det betyder at rækkefølgen er afgørende, ikke selve værdien. Jeg læser loggen igen for at se om den anden fejl hænger sammen med den første. '
  + 'Typerne passer, men en enkelt grænse mangler en vagt, som jeg tilføjer nu. Efter rettelsen er forskellen målbar: kaldet sker nu præcis én gang pr. runde.').split(' ')
let laesPos = 0
const ordListe = (n: number) => q.get('laes') === '1'
  ? Array.from({ length: n }, () => LAES[laesPos++ % LAES.length]!)
  : Array.from({ length: n }, (_, i) => ORD[(i * 7 + Math.floor(rnd() * 5)) % ORD.length])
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
  | { tool: { toolMs: number; navn?: string; uden?: 'round_complete'; steps?: string[] } }
  | { final: { ord: number; pakOrd: number; pakMs: number } }
  /** Slutsvar med EKSPLICIT markdown (fx en nummereret liste), streamet i tegnklumper som en rigtig token-strøm. Måling 21/12-2026. */
  | { finalMd: { tekst: string; pakTegn: number; pakMs: number } }
  /** En RIGTIG runde, som den ser ud i produktions-strømmen (målt 2/12-2026): tekstblokken ÅBNES først (tom), så tænkes der `taenkMs`, så kommer syntesens
   *  deltas ind i den allerede åbne tekstblok, så starter værktøjskaldet. Runden fødes af forrige `tool`/`runde` (round_start). */
  | { runde: { taenkMs: number; ord: number; pakOrd: number; pakMs: number; toolMs: number } }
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
    } else if ('runde' in st) {
      const R = st.runde, navn = `R${r}`
      const ti = idx++
      S({ type: 'content_block_start', index: ti, content_block: stempel({ type: 'text', text: '', phase: 'commentary', code_answer_protocol: 1 }) } as StreamEvent, `${navn}:syntese-aabnet`)
      const tj = idx++
      S({ type: 'content_block_start', index: tj, content_block: stempel({ type: 'thinking', thinking: '' }) } as StreamEvent, `${navn}:tanke-start`)
      const nT = Math.max(1, Math.round(R.taenkMs / 100))
      for (let k = 0; k < nT; k++) { S({ type: 'content_block_delta', index: tj, delta: { type: 'thinking_delta', thinking: ordListe(12).join(' ') + ' ' } } as StreamEvent); await sleep(100) }
      S({ type: 'content_block_stop', index: tj } as StreamEvent, `${navn}:tanke-slut`)
      const ord = ordListe(R.ord)
      for (let p = 0; p < ord.length; p += R.pakOrd) {
        const chunk = ord.slice(p, p + R.pakOrd).join(' ') + (p + R.pakOrd < ord.length ? ' ' : '.')
        S({ type: 'content_block_delta', index: ti, delta: { type: 'text_delta', text: chunk } } as StreamEvent, p === 0 ? `${navn}:foerste-delta` : undefined)
        if (p + R.pakOrd < ord.length) await sleep(R.pakMs)
      }
      S({ type: 'content_block_stop', index: ti } as StreamEvent, `${navn}:sidste-delta`)
      const tid = `${RUN}:capability:${r}`, i = idx++
      S({ type: 'content_block_start', index: i, content_block: stempel({ type: 'tool_use', id: tid, name: 'bash', input: {} }) } as StreamEvent, `${navn}:tool-start`)
      S({ type: 'content_block_delta', index: i, delta: { type: 'input_json_delta', partial_json: `{"command":"echo ${r}"}` } } as StreamEvent)
      S({ type: 'content_block_stop', index: i } as StreamEvent)
      const rkStep = rk ? { round_key: nøgle() } : {}
      sys('working_step', { tool_id: tid, status: 'running', action: 'bash', detail: `Kører bash ${r}`, er_vaerktoej: true, ...rkStep })
      await sleep(R.toolMs)
      sys('working_step', { tool_id: tid, status: 'done', action: 'bash', ...rkStep }, `${navn}:tool-faerdig`)
      sys('tool_result', { tool_use_id: tid, status: 'completed', result: 'ok' })
      sys('round_complete', { round_id: tid, tool_use_ids: [tid], ...(rk ? { round_key: nøgle() } : {}) }, `${navn}:round_complete`)
      r++; rundeNr++; fødsel()
    } else if ('tool' in st) {
      const navn = st.tool.navn ?? `R${r}`, tid = `${RUN}:capability:${r}`, i = idx++
      S({ type: 'content_block_start', index: i, content_block: stempel({ type: 'tool_use', id: tid, name: 'bash', input: {} }) } as StreamEvent, `${navn}:tool-start`)
      S({ type: 'content_block_delta', index: i, delta: { type: 'input_json_delta', partial_json: `{"command":"echo ${r}"}` } } as StreamEvent)
      S({ type: 'content_block_stop', index: i } as StreamEvent)
      const rkStep = rk ? { round_key: nøgle() } : {}
      sys('working_step', { tool_id: tid, status: 'running', action: 'bash', detail: `Kører bash ${r}`, er_vaerktoej: true, ...rkStep })
      // Valgfrie mellem-steps (visuel prøve): serveren skifter beskrivelse mens kaldet kører, så crossfaden kan ses.
      const trin = st.tool.steps ?? []
      for (let k = 0; k < trin.length; k++) { await sleep(st.tool.toolMs / (trin.length + 1)); sys('working_step', { tool_id: tid, status: 'running', action: 'bash', detail: trin[k], er_vaerktoej: true, ...rkStep }) }
      await sleep(st.tool.toolMs / (trin.length + 1))
      sys('working_step', { tool_id: tid, status: 'done', action: 'bash', ...rkStep }, `${navn}:tool-faerdig`)
      sys('tool_result', { tool_use_id: tid, status: 'completed', result: 'ok' })
      if (st.tool.uden !== 'round_complete') sys('round_complete', { round_id: tid, tool_use_ids: [tid], ...(rk ? { round_key: nøgle() } : {}) }, `${navn}:round_complete`)
      r++
      rundeNr++ // næste modelkald = næste runde
      fødsel()
    } else if ('final' in st) {
      await sleep(0)
      sys('final_answer_start', {}, 'finale:final_answer_start')
      await tekstBlok(st.final.ord, st.final.pakOrd, st.final.pakMs, stempel({ phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true, delivery: 'terminal' }), 'FINALE')
    } else if ('finalMd' in st) {
      await sleep(0)
      sys('final_answer_start', {}, 'finale:final_answer_start')
      const fi = idx++
      S({ type: 'content_block_start', index: fi, content_block: stempel({ type: 'text', text: '', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true, delivery: 'terminal' }) } as StreamEvent, 'FINALE:blok-start')
      const T = st.finalMd.tekst
      for (let p = 0; p < T.length; p += st.finalMd.pakTegn) {
        S({ type: 'content_block_delta', index: fi, delta: { type: 'text_delta', text: T.slice(p, p + st.finalMd.pakTegn) } } as StreamEvent, p === 0 ? 'FINALE:foerste-delta' : undefined)
        if (p + st.finalMd.pakTegn < T.length) await sleep(st.finalMd.pakMs)
      }
      S({ type: 'content_block_stop', index: fi } as StreamEvent, 'FINALE:sidste-delta')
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

// ───────────────────────── Afspilning af en OPTAGET server-trace ─────────────────────────
/** Afspiller optagne SSE-v2-frames (fra `docs/audits/data/2026-12-01-server-trace/`) med deres egen timing (`t` i sekunder). */
w.__afspil = async (frames: { t: number; ev: StreamEvent }[]) => {
  w.__start()
  log('mark', { mark: 'tur-start' })
  const start = performance.now()
  for (const f of frames) {
    const vent = f.t * 1000 - (performance.now() - start)
    if (vent > 0) await sleep(vent)
    w.__send(f.ev, f.ev.type === 'system_event' ? `sys:${f.ev.kind}` : undefined)
  }
  const tM = performance.now()
  while (!w.__log.some((l: any) => l.mark === 'onAnswerPaced') && performance.now() - tM < 60000) await sleep(100)
  await sleep(1500)
  w.__stop()
  return 'klar'
}
