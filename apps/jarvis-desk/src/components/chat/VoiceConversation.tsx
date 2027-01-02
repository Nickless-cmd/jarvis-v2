import { useEffect, useRef, useState, type RefObject } from 'react'
import { freshCaption } from '../../../../mobile/src/lib/liveLink'
import { createPortal } from 'react-dom'
import { ArrowUp, Camera, MessageSquareText, Mic, MicOff, RotateCcw, SlidersHorizontal, X } from 'lucide-react'
import type { useVoiceConversation, VoiceState } from '../../hooks/useVoiceConversation'
import { GodkendelsesKort } from '../feedback/GodkendelsesKort'
import { PauseAskKort } from '../feedback/PauseAskKort'
import './VoiceConversation.css'

const labels:Record<VoiceState,string> = {
  connecting:'Forbinder …', idle:'Klar', listening:'Jeg lytter', transcribing:'Forstår lyden',
  thinking:'Tænker', speaking:'Taler',
}

const name: Record<string,string> = {local:'Jarvis lokalt',device:'Enhedens stemme',elevenlabs:'ElevenLabs',openai:'OpenAI',edge:'Edge',unknown:'Ukendt',live:'OpenAI Live',jesper:'ElevenLabs Live','jesper-probe':'ElevenLabs · Lydprøve',probe:'OpenAI Live · Lydprøve'}

type Props = ReturnType<typeof useVoiceConversation> & {
  code?:boolean
  sessionId?:string | null
  camera:RefObject<HTMLInputElement | null>
}

export function VoiceConversation(p:Props) {
  const [reading,read]=useState(false)
  const [minimized,minimize]=useState(false)
  const [draft,change]=useState('')
  const thread=useRef<HTMLDivElement>(null)
  const bottom=useRef(true)
  const folded=minimized && !p.selecting && !p.blocked
  useEffect(()=>{
    if(!p.active || p.selecting){
      read(false)
      minimize(false)
      change('')
      bottom.current=true
    }
  },[p.active,p.selecting])
  useEffect(()=>{
    const list=thread.current
    if(list && bottom.current)list.scrollTop=list.scrollHeight
  },[reading,p.lines,folded])
  const panel = useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dialog=panel.current
    if (!p.active || !dialog) return
    dialog.showModal?.()
    return ()=>dialog.close?.()
  },[p.active,folded])
  if (!p.active) return null
  const probe=p.profile==='probe' || p.profile==='jesper-probe'
  const live=p.profile==='live' || p.profile==='jesper' || probe
  const push=!live && p.mode==='push'
  const speaking=p.state==='speaking'
  const busy=p.blocked || p.state==='connecting' || p.state==='transcribing' || (p.state==='thinking' && !p.workingStep)
  const talk=()=>{
    if(p.paused)p.pause()
    else if(p.needsAudio)p.enableAudio()
    else if(live && speaking)p.startListening()
    else if(live || p.muted)p.toggleMute()
    else if (p.state==='listening') p.stopListening()
    else p.startListening()
  }
  const status=p.blocked?'Venter på dit svar':p.paused?'Samtalen er på pause':p.needsAudio?'Lyden er sat på pause':p.muted && !speaking?'Mikrofon slået fra':labels[p.state]
  const controls=live && !probe && !p.selecting
  const showText=reading && controls && !p.blocked
  const ready=!p.paused && p.state!=='connecting' && !p.blocked
  const caption=showText?freshCaption(p.lines,p.caption):p.caption
  const camera=()=>{
    if(controls){p.hold();minimize(true)}
    else p.exit()
    p.camera.current?.click()
  }
  if(folded)return createPortal(
    <div className="voice-mini" role="group" aria-label="Samtale med Jarvis">
      <button type="button" aria-label="Tilbage til samtale" onClick={()=>minimize(false)}>
        {p.muted || p.paused?<MicOff size={16}/>:<Mic size={16}/>}
        {p.paused?'Pause':p.muted?'Mikrofon slukket':status}
      </button>
      {!p.paused && <button type="button" onClick={p.hold}>Pause</button>}
      <button type="button" aria-label="Afslut samtale" onClick={p.exit}><X size={20}/></button>
    </div>,document.body)
  return createPortal(
    <dialog className="voice-overlay" ref={panel} aria-label="Samtale med Jarvis"
      onCancel={e=>{e.preventDefault();p.exit()}}>
      <div className={showText?'voice-room with-text':'voice-room'}>
        <header><span>Jarvis · {p.code?'Code':'Chat'}</span>
          {controls && <div className="voice-view">
            <button type="button" aria-pressed={reading} onClick={()=>read(!reading)}>
              <MessageSquareText size={16}/>{reading?'Vis kugle':'Vis tekst'}
            </button>
            <button type="button" onClick={()=>minimize(true)}>Til chat</button>
          </div>}
          <button type="button" className="voice-close" aria-label="Afslut samtale" onClick={p.exit}><X size={24}/></button>
        </header>
        {p.selecting && !p.blocked ? <div className="voice-choices">
          <h2>Vælg lyd til samtalen</h2>
          {p.problem && <div role="alert">{p.problem}</div>}
          <div className="voice-actions">
            <button type="button" onClick={()=>p.choose('live')}>Start OpenAI Live</button>
            <button type="button" onClick={()=>p.choose('jesper')}>Start ElevenLabs Live</button>
          </div>
          <small>Du kan afbryde og tale videre. Tjenesten får løbende mikrofonlyd og svartekst. Opkald koster pr. minut. Dit valg huskes på denne enhed.</small>
          <div className="voice-actions">
            <button type="button" onClick={()=>p.choose('probe')}>Prøv OpenAI Live</button>
            <button type="button" onClick={()=>p.choose('jesper-probe')}>Prøv ElevenLabs Live</button>
          </div>
          <small>Sig “Hej Jarvis”. Lydprøven varer op til 26 sekunder. Intet sendes til Chat eller Code.</small>
          {p.classicSupported && <>
          <button type="button" onClick={()=>p.choose('local')}>Lokal talegenkendelse</button>
          <small>Mikrofonlyden bliver hos Jarvis. ElevenLabs eller OpenAI læser svaret op.</small>
          <div className="voice-actions">
            <button type="button" onClick={()=>p.choose('openai')}>OpenAI</button>
            <button type="button" onClick={()=>p.choose('elevenlabs')}>ElevenLabs</button>
          </div>
          <small>Den valgte tjeneste får én optagelse ad gangen og teksten til oplæsning.</small>
          </>}
        </div> : <>
        <div className="voice-middle">
          {showText && <div className="voice-lines" ref={thread} role="log" aria-label="Samtaletekst"
            onScroll={({currentTarget:e})=>{bottom.current=e.scrollHeight-e.scrollTop-e.clientHeight<48}}>
            {!p.lines.length && <small>Tal eller skriv til Jarvis</small>}
            {p.lines.map((line,i)=><div key={i} data-role={line.role}>
              <small>{line.role==='user'?'Du':'Jarvis'}</small>
              <div>{line.text}</div>
            </div>)}
          </div>}
          <button className="voice-orb" type="button" ref={p.orb} data-state={p.state} disabled={busy}
            aria-label={p.paused?'Fortsæt samtalen':p.needsAudio?'Slå lyden til':speaking?'Afbryd Jarvis':live?(p.muted?'Tænd mikrofon':'Sluk mikrofon'):p.state==='listening'?'Send det, jeg har sagt':'Tal med Jarvis'}
            onClick={e=>{if (!push || !e.detail) talk()}}
            onPointerDown={e=>{if (push) {e.currentTarget.setPointerCapture(e.pointerId);p.startListening()}}}
            onPointerUp={()=>{if (push) p.stopListening()}}
            onPointerCancel={()=>{if (push) p.toggleMute()}} />
          <div className="voice-status" role="status">{status}</div>
          {p.needsAudio && !p.blocked && <div className="voice-actions">
            <button type="button" onClick={p.enableAudio}>{live?'Tænd lyd':'Afspil svaret'}</button>
          </div>}
          {p.workingStep && !p.blocked && !p.needsAudio && <div className="voice-step">{p.workingStep}{p.paused || p.muted?'':' · Du kan tale videre'}</div>}
          {!p.blocked && caption && <div className="voice-caption">{caption}</div>}
          {p.problem && <div role="alert">{p.problem}</div>}
          {p.blocked && <div className="voice-decision">
            <GodkendelsesKort sessionId={p.sessionId ?? null}/><PauseAskKort/>
          </div>}
        </div>
        <footer>
          {showText && <form className="voice-write" onSubmit={e=>{
            e.preventDefault()
            if(ready && p.write(draft))change('')
          }}>
            <input aria-label="Skriv til Jarvis" placeholder="Skriv til Jarvis" maxLength={4000}
              enterKeyHint="send" value={draft} onChange={e=>change(e.target.value)}
              onKeyDown={e=>{if(e.key==='Enter' && e.nativeEvent.isComposing)e.preventDefault()}}/>
            <button type="submit" disabled={!ready || !draft.trim()} aria-label="Send"><ArrowUp size={21}/></button>
          </form>}
          <div className="voice-actions">
            {controls && p.lines.some(x=>x.role==='agent') && <button type="button" disabled={!ready}
              onClick={p.repeat}><RotateCcw size={16}/>Gentag</button>}
            {live && !probe && <button type="button" disabled={p.blocked} onClick={p.pause}>{p.paused?'Fortsæt samtalen':'Sæt på pause'}</button>}
            <button type="button" disabled={p.paused || p.state==='connecting'} aria-pressed={p.muted} onClick={p.toggleMute}>
              {p.muted ? <MicOff size={17}/> : <Mic size={17}/>}Slå mikrofon {p.muted?'til':'fra'}
            </button>
            <button type="button" onClick={camera}><Camera size={17}/>Kamera</button>
          </div>
          {!live && <div className="voice-switch" aria-label="Talemåde" role="group">
            <button type="button" aria-pressed={!push} onClick={()=>p.setMode('hands-free')}>Håndfri</button>
            <button type="button" aria-pressed={push} onClick={()=>p.setMode('push')}>Hold for at tale</button>
          </div>}
          <button type="button" className="voice-service" onClick={p.select} disabled={p.blocked || !!p.workingStep || p.state==='transcribing' || (p.state==='thinking' && !live) || (speaking && !live)}>
            <SlidersHorizontal size={15}/>Lyd · {live?name[p.profile]:'Mikrofon '+name[p.heardBy || p.profile]+
              ' · Stemme '+(p.lastProvider?name[p.lastProvider] || 'Ukendt':p.profile==='local'?'Auto':name[p.profile])}
          </button>
          <small>{p.paused?'Mikrofon og lyd er lukket. Arbejdet fortsætter.':probe?'Sig “Hej Jarvis” · Intet gemmes i chatten':live?p.muted?'Mikrofonen er slukket. Du kan stadig skrive.':'Tal ind over stemmen for at afbryde':speaking?'Tryk på kuglen for at afbryde':push?'Hold kuglen inde, mens du taler':'Tal frit, jeg sender, når du holder pause'}</small>
        </footer>
        </>}
      </div>
    </dialog>,document.body)
}
