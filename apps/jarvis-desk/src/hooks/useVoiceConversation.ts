import { useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { apiFetch, synthesizeTts, transcribeAudio, type ApiConfig } from '../lib/api'
import { resumeSpeech } from '../lib/resumeSpeech'
import { iphoneVoice } from '../lib/iphoneVoice'
import { spokenAnswer } from '../../../mobile/src/lib/spokenAnswer'
import { keepLive, type VoiceLine } from '../../../mobile/src/lib/liveLink'
import { openBrowserEleven } from '../lib/browserEleven'
import { openBrowserLive } from '../lib/browserLive'
import { speechGate, speechInput } from '../../../mobile/src/lib/speechLevel'
import type { ContentBlock } from '../lib/sseProtocol'
import { abonnérPauseLukket, pauseLukketSnapshot, erPauseLukket, pauseAskIn, pauseIdentitet } from '../lib/pauseAsk'

export type AudioProfile = 'local' | 'openai' | 'elevenlabs' | 'live' | 'probe' | 'jesper' | 'jesper-probe'
const realtime=(p:AudioProfile):p is 'live'|'probe'|'jesper'|'jesper-probe'=>
  p==='live'||p==='probe'||p==='jesper'||p==='jesper-probe'
const temporary=(p:AudioProfile)=>p==='probe'||p==='jesper-probe'
function preference(config:ApiConfig, account?:string, save?:AudioProfile):AudioProfile {
  if(!account)return 'local'
  try{
    const key='voice.provider.v1.'+JSON.stringify([config.apiBaseUrl,account])
    if(save && !temporary(save))localStorage.setItem(key,save)
    const value=localStorage.getItem(key)
    if(value==='live'||value==='jesper'||value==='openai'||value==='elevenlabs')return value
  }catch{ /* Private browsing can disable storage. */ }
  return 'local'
}
export type VoiceState = 'connecting' | 'idle' | 'listening' | 'transcribing' | 'thinking' | 'speaking'
export type VoiceMode = 'push' | 'hands-free'
export type Accepted = (runId: string, sessionId: string) => void
export interface VoiceStreamDeps {
  account?:string
  scope?:'chat'|'code'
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

type Job = { taken:string; ids: Set<string>; session: string; timeout?: ReturnType<typeof setTimeout> }
type Screen = { lines:VoiceLine[]; paused:boolean; needsAudio:boolean; selecting:boolean; profile:AudioProfile; heardBy:string; state: VoiceState; caption: string; problem: string; muted: boolean; lastProvider: string }
const normal: Screen = { lines:[], paused:false, needsAudio:false, selecting:false, profile:'local', heardBy:'', state:'idle', caption:'', problem:'', muted:false, lastProvider:'' }
const clean = (text:string) => text.replace(/<(think|thinking|reasoning)>[\s\S]*?(?:<\/\1>|$)/gi,'')
  .replace(/(?:\x60{3}|~~~)[\s\S]*?(?:\x60{3}|~~~|$)/g, ' ').replace(/\[([^\]]+)\]\([^)]+\)/g,'$1').trim()

/** The microphone, audio and acknowledged POST have separate lifetimes. */
function conversation(config:ApiConfig, deps:()=>VoiceStreamDeps, show:(next:Screen)=>void,
                      level:(value:number)=>void, mode:()=>VoiceMode) {
  const life = new AbortController()
  const phone=iphoneVoice()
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
  let live:ReturnType<typeof keepLive>|undefined
  const waiting:string[]=[]
  let wake:WakeLockSentinel|undefined
  let wakeId=0
  function screenOn(on:boolean){
    const sequence=++wakeId
    void wake?.release().catch(()=>{})
    wake=undefined
    if(on)void navigator.wakeLock?.request('screen').then(lock=>{
      if(sequence!==wakeId)void lock.release().catch(()=>{})
      else wake=lock
    }).catch(()=>{})
  }
  let respond:((delta:string,final:boolean)=>void)|undefined
  let callId=0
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
    if(stream)phone?.release()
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
    if(playing)phone?.stop()
    if(ui.needsAudio)paint({needsAudio:false})
    if (playing) window.speechSynthesis?.cancel()
    playing = false
  }

  function close() {
    life.abort()
    endLive()
    clearTimeout(resume)
    clearTimeout(job?.timeout)
    job = undefined
    release()
    silence()
    queue.length = 0
    phone?.close()
    void output?.close().catch(()=>{})
  }

  function idle() {
    if (!active()) return
    paint({state:'idle'})
    clearTimeout(resume)
    if (!live && !ui.selecting && mode()==='hands-free' && !ui.muted && !suspended)
      resume = setTimeout(()=>void listen(),180)
  }

  async function pump() {
    if (!active() || processing || playing || talking || suspended) return
    if(!live && realtime(ui.profile)){
      queue.length=0
      paint({selecting:true,state:'idle',problem:'Forbindelsen sluttede. Du kan læse svaret i samtalen.'})
      return
    }
    if(live){
      if(respond && queue.length){
        respond(queue.splice(0).join(' '), !job)
        if(!job)respond=undefined
      }
      return
    }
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
      const {blob,provider} = await synthesizeTts(config,text,{
        provider:ui.profile==='openai'||ui.profile==='elevenlabs'?ui.profile:'auto',
        openAIBackup:ui.profile==='local',signal:life.signal,
      })
      if (!valid()) return
      if(phone){
        paint({lastProvider:provider})
        phone.play(blob,needsAudio=>{
          if(valid())paint({needsAudio,state:needsAudio?'idle':'speaking'})
        },done)
        return
      }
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
      if(ui.profile!=='local'){
        paint({problem:'Den valgte stemme kunne ikke afspilles. Svaret står i samtalen.',lastProvider:''})
        done()
        return
      }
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

  function followUp(){
    if(!waiting.length || processing || suspended || !active() || !live || ui.paused)return
    if(!job){
      waiting.length=0
      paint({problem:'Opgaven sluttede, før opfølgningen nåede frem. Gentag den gerne.'})
    }else if(job.ids.size)void submit(waiting.shift()!)
  }

  async function submit(input:Blob|string) {
    processing = true
    try {
      let text:string
      if(typeof input==='string')text=input.trim()
      else{
        const chosen=ui.profile
        if(realtime(chosen))return
        paint({state:'transcribing',heardBy:''})
        const result = await transcribeAudio(config,input,input.type.includes('mp4')?'speech.m4a':'speech.webm',chosen,life.signal)
        if (!active() || suspended) return
        if(result.status!=='ok' || (chosen!=='local' && result.provider!==chosen)){
          paint({state:'idle',problem:'Talegenkendelsen fejlede. Prøv igen eller vælg en anden lydtjeneste.'})
          return
        }
        paint({heardBy:result.provider || ''})
        text=result.text.trim()
      }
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
        const next:Job = {taken:'',session:o.sessionId ?? '',ids:new Set()}
        job = next
        next.timeout=setTimeout(()=>{
          if (job!==next || !active() || next.ids.size) return
          job=undefined
          waiting.length=0
          paint({problem:'Mangler kvittering. Tjek samtalen, før du prøver igen.',state:'idle'})
        },20000)
        await o.sendMessage(text,(id,sid)=>{
          if (!active() || job!==next || !id || !sid || (next.session && next.session!==sid)) return
          clearTimeout(next.timeout)
          next.session=sid
          next.ids.add(id)
          followUp()
          update()
        })
      }
    } catch {
      if (job && !job.ids.size) {clearTimeout(job.timeout);job=undefined}
      respond?.('Jeg kunne ikke svare på det. Tjek samtalen, før du prøver igen.',!job)
      paint({problem:'Jeg kunne ikke svare på det. Tjek samtalen, før du prøver igen.'})
      idle()
    } finally {
      processing = false
      followUp()
      if (queue.length) void pump()
      else update()
    }
  }

  function stopListening() {
    if (recorder?.state === 'recording') recorder.stop()
    else if (preparing) { release(); paint({state:'idle'}) }
  }

  async function listen() {
    if(ui.needsAudio){enableAudio();return}
    if (live) {if(ui.state==='speaking')live.interrupt();return}
    if (!active() || ui.selecting || suspended || processing || preparing || recorder || ui.muted) return
    clearTimeout(resume)
    silence()
    paint({problem:''})
    preparing = true
    const id = ++capture
    try {
      const ms = await navigator.mediaDevices.getUserMedia({audio:speechInput})
      if (!active() || id!==capture) {ms.getTracks().forEach(t=>t.stop());return}
      stream = ms
      phone?.record()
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
      const measure = speechGate()
      let meter:AnalyserNode | undefined
      try {
        input = new AudioContext()
        meter = input.createAnalyser()
        meter.fftSize=2048
        input.createMediaStreamSource(ms).connect(meter)
        void input.resume().catch(()=>{})
      } catch { meter=undefined }
      const buf = new Float32Array(2048)
      const tick = ()=>{
        if (id!==capture || rec.state!=='recording') return
        if (meter) {
          meter.getFloatTimeDomainData(buf)
          const rms = Math.sqrt(buf.reduce((sum,n)=>sum+n*n,0)/buf.length)
          const db=20*Math.log10(Math.max(rms,1e-8))
          level(Math.max(0,Math.min(1,(db+60)/45)))
          const speech=measure(db,Date.now())
          talking=speech.talking || speech.starting
          if(speech.ended && mode()==='hands-free'){stopListening();return}
          if(!talking && queue.length){void pump();return}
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

  function endLive(){
    callId++
    screenOn(false)
    waiting.length=0
    live?.stop()
    if(live)phone?.release()
    live=undefined
    respond=undefined
  }
  function select(){
    if(!active() || processing || suspended || job || playing)return
    clearTimeout(resume)
    release()
    endLive()
    paint({selecting:true,state:'idle',problem:'',paused:false,needsAudio:false})
  }
  function choose(profile:AudioProfile){
    if(!active() || !ui.selecting || processing || suspended || job)return
    preference(config,deps().account,profile)
    paint({...normal,profile,muted:!realtime(profile) && ui.muted})
    if(!realtime(profile)){
      if(mode()==='hands-free' && !ui.muted)void listen()
      return
    }
    const id=++callId
    const valid=()=>active() && id===callId
    paint({state:'connecting'})
    phone?.record()
    const probe=temporary(profile)
    screenOn(true)
    live=keepLive(h=>profile==='jesper'||profile==='jesper-probe'
      ? openBrowserEleven(config,h,probe)
      : openBrowserLive(config,deps().scope??'chat',h,probe),{
      lines(lines){if(valid())paint({lines})},
      hold,
      playback(){
        const player=resumeSpeech(config,profile==='jesper'?'elevenlabs':'openai',needsAudio=>{
          if(valid() && !ui.paused)paint({needsAudio})
        })
        return {resume:player.resume,enableAudio:player.retry}
      },
      notice(problem){if(valid())paint({problem})},
      audioBlocked(needsAudio){if(valid())paint({needsAudio})},
      caption(role,text){
        if(!valid() || suspended)return
        paint({caption:(role==='user'?'Du · ':'Jarvis · ')+text.slice(-180)})
      },
      state(state){if(valid() && !suspended)paint({state})},
      failed(problem){
        if(!valid())return
        endLive()
        paint({state:'idle',problem,selecting:!job,muted:true,needsAudio:false})
      },
      receive(text,reply,typed){
        if(!valid() || suspended || (ui.muted && !typed) || probe || ui.paused)return
        respond=reply
        if(processing || (job && !job.ids.size)){
          if(waiting.length<4)waiting.push(text)
          else paint({problem:'Flere spørgsmål venter. Gentag det sidste, når der er plads.'})
          return
        }
        void submit(text)
      },
    },()=>valid() && !document.hidden,probe)
  }

  function start(){
    if(suspended)return
    const saved=preference(config,deps().account)
    if(!realtime(saved) && typeof MediaRecorder==='undefined'){
      paint({selecting:true})
    }else if(saved==='local'){
      if(mode()==='hands-free')void listen()
    }else{
      paint({selecting:true})
      choose(saved)
    }
  }

  function hold(){
    if(!live || temporary(ui.profile))return false
    if(!ui.paused)pause(true)
    return true
  }
  function pause(force=false){
    if(!live || temporary(ui.profile) || (!force && (suspended || document.hidden)))return
    const paused=force || !ui.paused
    paint({paused,needsAudio:false,state:paused||ui.muted?'idle':'connecting',problem:''})
    screenOn(!paused)
    if(paused)phone?.release()
    else if(!ui.muted)phone?.record()
    live.pause(paused)
    if(!paused)followUp()
  }

  function update() {
    if (!active()) return
    const o = deps()
    if (o.blocked && !suspended) {
      suspended=true
      live?.mute(true)
      release()
      silence()
      paint({state:'idle'})
    } else if (suspended && !o.blocked) {
      suspended=false
      void live?.mute(ui.muted)
      followUp()
      if (queue.length) void pump()
      else if(live)paint({state:ui.paused?'idle':'listening'})
      else idle()
    }
    if (!job || !job.ids.size || o.turnSession!==job.session || !o.runId || !job.ids.has(o.runId)) return
    if(live && (o.status==='working' || o.status==='done')){
      const final=o.status==='done'
      const raw=o.blocks.flatMap(b=>b?.type==='text'?[b.text]:[]).join(' ')
      const prefix=!!job.taken
      const delta=spokenAnswer(job,raw,final)
      if(final)job=undefined
      if(delta || final){
        queue.push((prefix && delta?' ':'')+(delta ?? ''))
        void pump()
      }
      return
    }
    if (o.status==='working') {
      if (!live && !suspended && !processing && ui.state==='thinking' && mode()==='hands-free' &&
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

  function enableAudio(){
    if(!active() || suspended || !ui.needsAudio)return
    if(live)live.enableAudio()
    else phone?.retry()
  }

  function toggleMute() {
    if(suspended || ui.selecting || ui.paused)return
    if(live){
      if(!ui.muted || ui.state!=='connecting'){
        if(ui.muted)phone?.record()
        void live.mute(!ui.muted)
        paint({muted:!ui.muted})
      }
      return
    }
    if (ui.muted) {paint({muted:false});if (!playing) void listen()}
    else {release();paint({muted:true,...(!playing && !processing ? {state:'idle' as const} : {})})}
  }

  function change(next:VoiceMode) {
    if (next==='push') {
      clearTimeout(resume)
      if (preparing || recorder) {release();paint({state:'idle'})}
    } else if (!playing && !processing) void listen()
  }
  function write(text:string){
    return !suspended && waiting.length<4 && !!live?.write(text)
  }
  function repeat(){return !suspended && !!live?.repeat()}
  return { start, pause, hold, write, repeat, listen, stopListening, close, update, toggleMute, change, select, choose, enableAudio }
}

export function useVoiceConversation(config:ApiConfig | undefined, deps:VoiceStreamDeps) {
  const [active,setActive] = useState(false)
  const [screen,setScreen] = useState(normal)
  const [mode,setMode] = useState<VoiceMode>('hands-free')
  const orb = useRef<HTMLButtonElement>(null)
  const call = useRef<ReturnType<typeof conversation> | null>(null)
  const latest = useRef({config,deps,mode})
  const supported = !!config && typeof navigator!=='undefined' && !!navigator.mediaDevices?.getUserMedia &&
    (typeof MediaRecorder!=='undefined' || typeof RTCPeerConnection!=='undefined')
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
        old.deps.account!==deps.account || (old.deps.sessionId && old.deps.sessionId!==deps.sessionId)) {exit();return}
    call.current?.update()
  })
  useLayoutEffect(()=>{
    const hidden=()=>{if (document.hidden && !call.current?.hold()) exit()}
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
    next.start()
  },[supported])
  return {...screen,active,supported,classicSupported:typeof MediaRecorder!=='undefined',orb,mode,blocked,enter,exit,
    workingStep: deps.turnSession===deps.sessionId && deps.status==='working'
      ? deps.workingStep || (deps.blocks.some(b=>b?.type==='tool_use') ? 'Arbejder i baggrunden' : null)
      : null,
    write:(text:string)=>call.current?.write(text) ?? false,
    repeat:()=>call.current?.repeat() ?? false,
    hold:()=>call.current?.hold() ?? false,
    pause:()=>call.current?.pause(),
    enableAudio:()=>call.current?.enableAudio(),
    select:()=>call.current?.select(),
    choose:(profile:AudioProfile)=>call.current?.choose(profile),
    setMode:(next:VoiceMode)=>{setMode(next);call.current?.change(next)},
    startListening:()=>void call.current?.listen(),
    stopListening:()=>call.current?.stopListening(),
    toggleMute:()=>call.current?.toggleMute()}
}
