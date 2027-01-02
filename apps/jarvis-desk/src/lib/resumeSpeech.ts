import { synthesizeTts, type ApiConfig } from './api'
import { appleTouch, prepareAudio } from './iphoneVoice'

// A new WebRTC session has no previous audio turn. Use a short-lived URL
// and the chosen voice service for the pending answer, with tap-to-retry.
export function resumeSpeech(config:ApiConfig,provider:'openai'|'elevenlabs',blocked?:(value:boolean)=>void){
  let audio:HTMLAudioElement|undefined
  if(appleTouch()){audio=new Audio();prepareAudio(audio)}
  let retry:(()=>void)|undefined
  async function resume(text:string,signal:AbortSignal){
    const {blob}=await synthesizeTts(config,text,{provider,signal})
    if(signal.aborted)return
    const player=audio??=new Audio()
    const url=URL.createObjectURL(blob)
    try{
      await new Promise<void>((resolve,reject)=>{
        let timer:ReturnType<typeof setTimeout>|undefined
        function finish(error?:Error){
          clearTimeout(timer)
          signal.removeEventListener('abort',cancel)
          player.onplaying=player.onended=player.onerror=null
          player.pause()
          player.removeAttribute('src')
          retry=undefined
          blocked?.(false)
          if(error)reject(error)
          else resolve()
        }
        const cancel=()=>finish()
        const start=()=>{
          clearTimeout(timer)
          blocked?.(false)
          const wait=()=>{if(!signal.aborted && retry===start)blocked?.(true)}
          timer=setTimeout(()=>{if(player.paused)wait()},3200)
          try{void player.play().catch(wait)}catch{wait()}
        }
        signal.addEventListener('abort',cancel,{once:true})
        player.src=url
        player.onended=cancel
        player.onerror=()=>finish(Error('Afspilning mislykkedes'))
        player.onplaying=()=>{clearTimeout(timer);blocked?.(false)}
        retry=start
        start()
      })
    }finally{URL.revokeObjectURL(url)}
  }
  return {resume,retry:()=>{if(!retry)return false;retry();return true}}
}
