import { useEffect, useRef, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { Camera, Mic, MicOff, X } from 'lucide-react'
import type { useVoiceConversation, VoiceState } from '../../hooks/useVoiceConversation'
import { GodkendelsesKort } from '../feedback/GodkendelsesKort'
import { PauseAskKort } from '../feedback/PauseAskKort'
import './VoiceConversation.css'

const labels:Record<VoiceState,string> = {
  idle:'Klar', listening:'Jeg lytter', transcribing:'Forstår lyden',
  thinking:'Tænker', speaking:'Taler',
}

type Props = ReturnType<typeof useVoiceConversation> & {
  code?:boolean
  sessionId?:string | null
  camera:RefObject<HTMLInputElement | null>
}

export function VoiceConversation(p:Props) {
  const panel = useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dialog=panel.current
    if (!p.active || !dialog) return
    dialog.showModal?.()
    return ()=>dialog.close?.()
  },[p.active])
  if (!p.active) return null
  const push=p.mode==='push'
  const speaking=p.state==='speaking'
  const busy=p.blocked || p.state==='transcribing' || (p.state==='thinking' && !p.workingStep)
  const talk=()=>{
    if (p.muted) p.toggleMute()
    else if (p.state==='listening') p.stopListening()
    else p.startListening()
  }
  const status=p.blocked?'Venter på dit svar':p.muted && !speaking?'Mikrofon slået fra':labels[p.state]
  return createPortal(
    <dialog className="voice-overlay" ref={panel} aria-label="Samtale med Jarvis"
      onCancel={e=>{e.preventDefault();p.exit()}} onClose={p.exit}>
      <div className="voice-room">
        <header><span>Jarvis · {p.code?'Code':'Chat'}</span>
          <button type="button" className="voice-close" aria-label="Afslut samtale" onClick={p.exit}><X size={24}/></button>
        </header>
        <div className="voice-middle">
          <button className="voice-orb" type="button" ref={p.orb} data-state={p.state} disabled={busy}
            aria-label={speaking?'Afbryd Jarvis':p.state==='listening'?'Send det, jeg har sagt':'Tal med Jarvis'}
            onClick={e=>{if (!push || !e.detail) talk()}}
            onPointerDown={e=>{if (push) {e.currentTarget.setPointerCapture(e.pointerId);p.startListening()}}}
            onPointerUp={()=>{if (push) p.stopListening()}}
            onPointerCancel={()=>{if (push) p.toggleMute()}} />
          <div className="voice-status" role="status">{status}</div>
          {p.workingStep && !p.blocked && <div className="voice-step">{p.workingStep} · Du kan tale videre</div>}
          {!p.blocked && p.caption && <div className="voice-caption">{p.caption}</div>}
          {p.problem && <div role="alert">{p.problem}</div>}
          {p.blocked && <div className="voice-decision">
            <GodkendelsesKort sessionId={p.sessionId ?? null}/><PauseAskKort/>
          </div>}
        </div>
        <footer>
          <div className="voice-actions">
            <button type="button" aria-pressed={p.muted} onClick={p.toggleMute}>
              {p.muted ? <MicOff size={17}/> : <Mic size={17}/>}Slå mikrofon {p.muted?'til':'fra'}
            </button>
            <button type="button" onClick={()=>{p.exit();p.camera.current?.click()}}><Camera size={17}/>Kamera</button>
          </div>
          <div className="voice-switch" aria-label="Talemåde" role="group">
            <button type="button" aria-pressed={!push} onClick={()=>p.setMode('hands-free')}>Håndfri</button>
            <button type="button" aria-pressed={push} onClick={()=>p.setMode('push')}>Hold for at tale</button>
          </div>
          <small>{speaking?'Tryk på kuglen for at afbryde':push?'Hold kuglen inde, mens du taler':'Tal frit, jeg sender, når du holder pause'}
            {p.lastProvider ? ' · '+({device:'Enhedens stemme',elevenlabs:'ElevenLabs',openai:'OpenAI',edge:'Edge'}[p.lastProvider] ?? p.lastProvider) : ''}</small>
        </footer>
      </div>
    </dialog>,document.body)
}
