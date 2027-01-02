/** WebKit grants playback to the element started by the user's tap.
 * Keep that element for the entire call, including after releasing the mic.
 * The media playback route also avoids Web Audio's silent-switch behaviour. */
type Route = 'auto' | 'playback' | 'play-and-record'
type AudioSession = {type:Route}

export function appleTouch(){
  return /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform==='MacIntel' && navigator.maxTouchPoints>1)
}

// 20 ms of silent, mono PCM at 8 kHz. No external URL or microphone data.
const unlock='data:audio/wav;base64,UklGRmQBAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YUABAAAA'+'A'.repeat(426)+'=='

export function prepareAudio(audio:HTMLAudioElement) {
  audio.setAttribute('playsinline','')
  audio.preload='auto'
  audio.src=unlock
  try { void audio.play().catch(()=>{ /* A visible play button handles a later block. */ }) }
  catch { /* Older WebKit may not return a promise. */ }
}

export function iphoneVoice(){
  if(!appleTouch())return
  const session=(navigator as Navigator & {audioSession?:AudioSession}).audioSession
  const before=session?.type ?? 'auto'
  function route(type:Route){
    try { if(session && session.type!==type)session.type=type }
    catch { /* Audio Session API is optional. Native media playback still works. */ }
  }
  const audio=new Audio()
  route('playback')
  prepareAudio(audio)
  let url=''
  let timer:ReturnType<typeof setTimeout>|undefined
  let attempt=0
  let retry:(()=>void)|undefined
  function stop(){
    ++attempt
    clearTimeout(timer)
    retry=undefined
    audio.onplaying=audio.onpause=audio.onended=audio.onerror=null
    audio.pause()
    if(url)URL.revokeObjectURL(url)
    url=''
    audio.removeAttribute('src')
    audio.load()
  }
  function play(blob:Blob, blocked:(needsTap:boolean)=>void, ended:()=>void){
    stop()
    route('playback')
    url=URL.createObjectURL(blob)
    audio.src=url
    const start=()=>{
      const current=++attempt
      const valid=()=>current===attempt
      const wait=()=>{
        if(!valid() || audio.ended)return
        ++attempt
        clearTimeout(timer)
        audio.pause()
        retry=start
        blocked(true)
      }
      retry=undefined
      blocked(false)
      audio.onended=()=>{if(valid()){stop();ended()}}
      audio.onpause=()=>{if(audio.paused && audio.currentTime>0)wait()}
      audio.onerror=wait
      audio.onplaying=()=>{if(valid())clearTimeout(timer)}
      timer=setTimeout(()=>{if(audio.paused || audio.currentTime===0)wait()},3200)
      try{void audio.play().catch(wait)}catch{wait()}
    }
    start()
  }
  return {play,stop,retry:()=>retry?.(),record:()=>route('play-and-record'),
    release:()=>route('playback'),close:()=>{stop();route(before)}}
}
