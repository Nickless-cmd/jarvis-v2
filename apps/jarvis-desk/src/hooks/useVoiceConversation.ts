import { useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { apiFetch, synthesizeTts, transcribeAudio, type ApiConfig } from '../lib/api'
import type { ContentBlock } from '../lib/sseProtocol'
import { abonnérPauseLukket, pauseLukketSnapshot, erPauseLukket, pauseAskIn, pauseIdentitet } from '../lib/pauseAsk'

export type VoiceState = 'idle' | 'listening' | 'transcribing' | 'thinking' | 'speaking'
export type VoiceMode = 'push' | 'hands-free'
export type Accepted = (runId: string, sessionId: string) => void
export interface VoiceStreamDeps {
  sessionId?: string | null
  turnSession?: string | null
  runId?: string | null
  status: string
  blocks: ContentBlock[]
  workingStep?: string | null
  blocked?: boolean
  busy?: boolean
  sendMessage: (text: string, accepted: Accepted) => void | Promise<void>
}

type Job = { ids: Set<string>; session: string; timeout?: ReturnType<typeof setTimeout> }
type Screen = { state: VoiceState; caption: string; problem: string; muted: boolean; lastProvider: string }
const normal: Screen = { state:'idle', caption:'', problem:'', muted:false, lastProvider:'' }
const clean = (text:string) => text.replace(/<(think|thinking|reasoning)>[\s\S]*?(?:<\/\1>|$)/gi,'')
  .replace(/(?:\x60{3}|~~~)[\s\S]*?(?:\x60{3}|~~~|$)/g, ' ').replace(/\[([^\]]+)\]\([^)]+\)/g,'$1').trim()

/** The microphone, audio and acknowledged POST have separate lifetimes. */
function conversation(config:ApiConfig, deps:()=>VoiceStreamDeps, show:(next:Screen)=>void,
                      level:(value:number)=>void, mode:()=>VoiceMode) {
  const life = new AbortController()
  let ui = normal
  let job:Job | undefined
  let recorder:MediaRecorder | undefined
  let stream:MediaStream | undefined
  let input:AudioContext | undefined
  let output:AudioContext | undefined
  let source:AudioBufferSourceNode | undefined
  let frame = 0, capture = 0, playback = 0
  let talking = false, preparing = false, processing = false, playing = false, suspended = false
  let resume:ReturnType<typeof setTimeout> | undefined
  const queue:string[] = []
  const active = () => !life.signal.aborted
  const paint = (next:Partial<Screen>) => {
    if (active()) show(ui = {...ui,...next})
  }

  function release() {
    capture++
    preparing = false
    cancelAnimationFrame(frame)
    if (recorder) {
      recorder.onstop = null
      recorder.ondataavailable = null
      if (recorder.state !== 'inactive') recorder.stop()
    }
    recorder = undefined
    stream?.getTracks().forEach(track=>track.stop())
    stream = undefined
    void input?.close().catch(()=>{})
    input = undefined
    talking = false
    level(0)
  }

  function silence() {
    playback++
    if (source) {
      source.onended = null
      try { source.stop() } catch { /* already stopped */ }
      source.disconnect()
      source = undefined
    }
    if (playing) window.speechSynthesis?.cancel()
    playing = false
  }

  function close() {
    life.abort()
    clearTimeout(resume)
    clearTimeout(job?.timeout)
    job = undefined
    release()
    silence()
    queue.length = 0
    void output?.close().catch(()=>{})
  }

  function idle() {
    if (!active()) return
    paint({state:'idle'})
    clearTimeout(resume)
    if (mode()==='hands-free' && !ui.muted && !suspended)
      resume = setTimeout(()=>void listen(),180)
  }

  async function pump() {
    if (!active() || processing || playing || talking || suspended) return
    const text = queue.shift()
    if (!text) { if (!recorder) idle(); return }
    release()
    clearTimeout(resume)
    playing = true
    const seq = ++playback
    const valid = () => active() && playback === seq
    paint({state:'speaking',caption:'Jarvis · '+text.slice(0,200)})
    const done = () => {
      if (!valid()) return
      playback++
      source = undefined
      playing = false
      if (queue.length) void pump()
      else idle()
    }
    try {
      const {blob,provider} = await synthesizeTts(config,text)
      if (!valid()) return
      const ac = output ??= new AudioContext()
      if (ac.state === 'suspended') await ac.resume()
      const buffer = await ac.decodeAudioData(await blob.arrayBuffer())
      if (!valid()) return
      source = ac.createBufferSource()
      source.buffer = buffer
      source.connect(ac.destination)
      source.onended = done
      paint({lastProvider:provider})
      source.start()
    } catch {
      if (!valid()) return
      try {
        const utterance = new SpeechSynthesisUtterance(text)
        utterance.lang='da-DK'
        utterance.onend=utterance.onerror=done
        paint({lastProvider:'device'})
        window.speechSynthesis.speak(utterance)
      } catch {
        paint({problem:'Kunne ikke afspille svaret. Du kan læse det i samtalen.'})
        done()
      }
    }
  }

  async function submit(blob:Blob) {
    processing = true
    paint({state:'transcribing'})
    try {
      const result = await transcribeAudio(config,blob)
      if (!active() || suspended) return
      const text = result.status==='ok' ? result.text.trim() : ''
      if (!text) { idle(); return }
      paint({state:'thinking',caption:'Du · '+text.slice(0,200)})
      const own = job
      if (own) {
        const run = own.ids.values().next().value
        if (!run || !own.session || own.session!==deps().sessionId) throw new Error()
        const reply = await apiFetch<{run_id:string;session_id:string;text:string}>(config,'/chat/voice/reply',{
          method:'POST', timeoutMs:45000, signal:life.signal,
          body:{session_id:own.session,run_id:run,message:text},
        })
        if (!active() || suspended || reply.session_id!==own.session || reply.run_id!==run ||
            own.session!==deps().sessionId || !reply.text?.trim()) throw new Error()
        queue.unshift(clean(reply.text))
      } else {
        const o = deps()
        if (o.busy || ['working','reconnecting','hung'].includes(o.status)) throw new Error()
        const next:Job = {session:o.sessionId ?? '',ids:new Set()}
        job = next
        next.timeout=setTimeout(()=>{
          if (job!==next || !active() || next.ids.size) return
          job=undefined
          paint({problem:'Mangler kvittering. Tjek samtalen, før du prøver igen.',state:'idle'})
        },20000)
        await o.sendMessage(text,(id,sid)=>{
          if (!active() || job!==next || !id || !sid || (next.session && next.session!==sid)) return
          clearTimeout(next.timeout)
          next.session=sid
          next.ids.add(id)
          update()
        })
      }
    } catch {
      if (job && !job.ids.size) {clearTimeout(job.timeout);job=undefined}
      paint({problem:'Jeg kunne ikke svare på det. Tjek samtalen, før du prøver igen.'})
      idle()
    } finally {
      processing = false
      if (queue.length) void pump()
      else update()
    }
  }

  function stopListening() {
    if (recorder?.state === 'recording') recorder.stop()
    else if (preparing) { release(); paint({state:'idle'}) }
  }

  async function listen() {
    if (!active() || suspended || processing || preparing || recorder || ui.muted) return
    clearTimeout(resume)
    silence()
    paint({problem:''})
    preparing = true
    const id = ++capture
    try {
      const ms = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}})
      if (!active() || id!==capture) {ms.getTracks().forEach(t=>t.stop());return}
      stream = ms
      const chunks:Blob[]=[]
      const rec = recorder = new MediaRecorder(ms)
      rec.ondataavailable = e=>{if (e.data.size) chunks.push(e.data)}
      rec.onstop = ()=>{
        if (!active() || id!==capture) return
        const blob = new Blob(chunks,{type:rec.mimeType || 'audio/webm'})
        release()
        if (blob.size) void submit(blob)
        else idle()
      }
      rec.start()
      preparing = false
      paint({state:'listening'})
      const began = Date.now()
      let quiet = 0
      let meter:AnalyserNode | undefined
      try {
        input = new AudioContext()
        meter = input.createAnalyser()
        meter.fftSize=512
        input.createMediaStreamSource(ms).connect(meter)
        void input.resume().catch(()=>{})
      } catch { meter=undefined }
      const buf = new Uint8Array(512)
      const tick = ()=>{
        if (id!==capture || rec.state!=='recording') return
        if (meter) {
          meter.getByteTimeDomainData(buf)
          const rms = Math.sqrt(buf.reduce((sum,n)=>sum+((n-128)/128)**2,0)/buf.length)
          level(Math.min(1,rms*8))
          if (rms>0.015) {talking=true;quiet=0}
          else if (talking && !quiet) quiet=Date.now()
          if (quiet && Date.now()-quiet>1000 && mode()==='hands-free') {stopListening();return}
        }
        if (Date.now()-began>30000) {
          if (talking || !meter) stopListening()
          else { release();paint({state:'idle',problem:'Jeg hørte ikke noget. Tryk for at tale igen.'}) }
          return
        }
        frame=requestAnimationFrame(tick)
      }
      frame=requestAnimationFrame(tick)
    } catch {
      if (id!==capture) return
      release()
      paint({state:'idle',problem:'Giv Jarvis adgang til mikrofonen, og prøv igen.'})
    }
  }

  function update() {
    if (!active()) return
    const o = deps()
    if (o.blocked && !suspended) {
      suspended=true
      release()
      silence()
      paint({state:'idle'})
    } else if (suspended && !o.blocked) {
      suspended=false
      if (queue.length) void pump()
      else idle()
    }
    if (!job || !job.ids.size || o.turnSession!==job.session || !o.runId || !job.ids.has(o.runId)) return
    if (o.status==='working') {
      if (!suspended && !processing && ui.state==='thinking' && mode()==='hands-free' &&
          (o.workingStep || o.blocks.some(b=>b?.type==='tool_use'))) void listen()
      return
    }
    if (o.status==='done') {
      job=undefined
      const answer=clean(o.blocks.flatMap(b=>b?.type==='text'?[b.text]:[]).join(' '))
      if (answer) {queue.push(answer);void pump()}
      else if (!recorder && !processing) idle()
    } else if (o.status==='error' || o.status==='interrupted') {
      job=undefined
      paint({problem:'Forbindelsen blev afbrudt. Se samtalen.'})
      if (!recorder && !processing) idle()
    }
  }

  function toggleMute() {
    if (ui.muted) {paint({muted:false});if (!playing) void listen()}
    else {release();paint({muted:true,...(!playing && !processing ? {state:'idle' as const} : {})})}
  }

  function change(next:VoiceMode) {
    if (next==='push') {
      clearTimeout(resume)
      if (preparing || recorder) {release();paint({state:'idle'})}
    } else if (!playing && !processing) void listen()
  }
  return { listen, stopListening, close, update, toggleMute, change }
}

export function useVoiceConversation(config:ApiConfig | undefined, deps:VoiceStreamDeps) {
  const [active,setActive] = useState(false)
  const [screen,setScreen] = useState(normal)
  const [mode,setMode] = useState<VoiceMode>('hands-free')
  const orb = useRef<HTMLButtonElement>(null)
  const call = useRef<ReturnType<typeof conversation> | null>(null)
  const latest = useRef({config,deps,mode})
  const supported = !!config && typeof navigator!=='undefined' && !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder!=='undefined'
  useSyncExternalStore(abonnérPauseLukket,pauseLukketSnapshot,pauseLukketSnapshot)
  const ask = active ? pauseAskIn(deps.blocks.filter(Boolean)) : null
  const blocked = !!deps.blocked || !!(ask && !erPauseLukket(pauseIdentitet(ask)))
  const exit = useCallback(()=>{
    call.current?.close()
    call.current=null
    setActive(false)
    setScreen(normal)
  },[])
  useLayoutEffect(()=>{
    const old = latest.current
    latest.current={config,deps:{...deps,blocked},mode}
    if (old.config?.authToken!==config?.authToken || old.config?.apiBaseUrl!==config?.apiBaseUrl ||
        (old.deps.sessionId && old.deps.sessionId!==deps.sessionId)) {exit();return}
    call.current?.update()
  })
  useLayoutEffect(()=>{
    const hidden=()=>{if (document.hidden) exit()}
    document.addEventListener('visibilitychange',hidden)
    return ()=>{document.removeEventListener('visibilitychange',hidden);call.current?.close();call.current=null}
  },[exit])
  const enter=useCallback(()=>{
    const now=latest.current
    if (!supported || !now.config || call.current) return
    const next=conversation(now.config,()=>latest.current.deps,setScreen,
      n=>orb.current?.style.setProperty('--level',String(n)),()=>latest.current.mode)
    call.current=next
    setActive(true)
    next.update()
    if (now.mode==='hands-free') void next.listen()
  },[supported])
  return {...screen,active,supported,orb,mode,blocked,enter,exit,
    workingStep: deps.turnSession===deps.sessionId && deps.status==='working'
      ? deps.workingStep || (deps.blocks.some(b=>b?.type==='tool_use') ? 'Arbejder i baggrunden' : null)
      : null,
    setMode:(next:VoiceMode)=>{setMode(next);call.current?.change(next)},
    startListening:()=>void call.current?.listen(),
    stopListening:()=>call.current?.stopListening(),
    toggleMute:()=>call.current?.toggleMute()}
}
