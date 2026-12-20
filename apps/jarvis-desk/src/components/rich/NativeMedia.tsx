import {useEffect, useRef, useState} from 'react'
import {safeImageSrc} from '../../lib/sanitize'
import type {NativeSpec} from './parseNativeRich'
import '../../styles/native-media.css'
const Heading=({title}:{title:string})=>title?<h4 className="native-rich-title">{title}</h4>:null
/** A stable frame survives loading, failure and retry; it never triggers tools. */
function MediaImage({src,alt}:{src:string;alt:string}) {
 const [state,setState]=useState<'loading'|'ready'|'failed'>('loading')
 const [attempt,setAttempt]=useState(0)
 const safe=safeImageSrc(src)
 return <div className="native-media-frame">
  {safe && state!=='failed' && <img key={attempt} src={safe} alt={alt} loading="lazy" onLoad={()=>setState('ready')} onError={()=>setState('failed')}/>}
  {!safe ? <p role="status">Billedkilden er ikke tilladt. {alt}</p> : state==='failed' ? <div role="status"><p>Billedet kunne ikke indlæses. {alt}</p><button type="button" onClick={()=>{setState('loading');setAttempt(a=>a+1)}}>Prøv billedet igen</button></div> : state==='loading' ? <span className="native-media-loading" role="status">Indlæser billede…</span>:null}
 </div>
}
export function BilledeFlade({spec}:{spec:Extract<NativeSpec,{type:'image'}>}) {
 return <figure className="native-rich native-image" aria-label={spec.title||spec.alt||'Billede'}><Heading title={spec.title}/><MediaImage key={spec.src} src={spec.src} alt={spec.alt}/>{spec.caption&&<figcaption>{spec.caption}</figcaption>}</figure>
}
export function GalleriFlade({spec}:{spec:Extract<NativeSpec,{type:'carousel'}>}) {
 const [active,setActive]=useState(0),i=Math.min(active,spec.items.length-1),item=spec.items[i]!
 return <section className="native-rich native-carousel" aria-label={spec.title||'Galleri'}><Heading title={spec.title}/>
  <div className="native-carousel-kort">{item.src&&<MediaImage key={item.src} src={item.src} alt={item.label}/>}<strong>{item.label}</strong>{item.detail&&<p>{item.detail}</p>}</div>
  <div className="native-carousel-styring"><button type="button" aria-label="Forrige" onClick={()=>setActive(n=>(n-1+spec.items.length)%spec.items.length)}>‹</button><span aria-live="polite">{i+1} / {spec.items.length}</span><button type="button" aria-label="Næste" onClick={()=>setActive(n=>(n+1)%spec.items.length)}>›</button></div>
 </section>
}
export function YoutubeFlade({spec}:{spec:Extract<NativeSpec,{type:'youtube'}>}) {
 const [loaded,setLoaded]=useState(false),[failed,setFailed]=useState(false)
 return <figure className="native-rich native-youtube" aria-label={spec.title||'Video'}><Heading title={spec.title}/>
  <div className="native-youtube-ramme">{loaded&&!failed?<iframe src={`https://www.youtube-nocookie.com/embed/${spec.videoId}?rel=0`} title={spec.title||'YouTube-video'} sandbox="allow-scripts allow-same-origin allow-presentation" referrerPolicy="no-referrer" allow="encrypted-media; picture-in-picture" allowFullScreen onError={()=>setFailed(true)}/>:<button type="button" onClick={()=>{setLoaded(true);setFailed(false)}}>Indlæs video fra YouTube</button>}</div>
  <p>{failed?'Videoen kunne ikke indlæses. ':loaded?'Afspilning kan ikke bekræftes af klienten. ':'Videoen hentes først ved dit valg; YouTube modtager forespørgslen. '}<a href={`https://www.youtube.com/watch?v=${spec.videoId}`} target="_blank" rel="noopener noreferrer">Åbn video hos kilden</a></p>{spec.caption&&<figcaption>{spec.caption}</figcaption>}
 </figure>
}
export function VendekortFlade({spec}:{spec:Extract<NativeSpec,{type:'flashcard'}>}) {
 const [flipped,setFlipped]=useState(false),[index,setIndex]=useState(0),[known,setKnown]=useState(0)
 const cards=spec.cards??[{front:spec.front,back:spec.back}],card=cards[Math.min(index,cards.length-1)]!,done=index>=cards.length
 const answer=(correct:boolean)=>{setKnown(n=>n+(correct?1:0));setIndex(n=>Math.min(n+1,cards.length));setFlipped(false)}
 return <section className="native-rich native-flashcard" aria-label={spec.title||'Vendekort'}><Heading title={spec.title}/>
  {done?<><p role="status">Session færdig · {known} af {cards.length} kendt, {cards.length-known} til øvelse.</p><button type="button" onClick={()=>{setIndex(0);setKnown(0);setFlipped(false)}}>Start igen</button></>:<><button type="button" className="native-flashcard-kort" onClick={()=>setFlipped(v=>!v)} aria-pressed={flipped}><span className="native-flashcard-side">{flipped?card.back:card.front}</span><span className="native-flashcard-hjaelp">{flipped?'Klik for forsiden':'Klik for bagsiden'}</span></button>
  {spec.cards&&<><p aria-live="polite">{index} af {cards.length} gennemgået</p>{flipped&&<div><button type="button" onClick={()=>answer(true)}>Jeg vidste det</button><button type="button" onClick={()=>answer(false)}>Øv igen</button></div>}</>}</>}
 </section>
}

/** Preflight JSON: Lottie's malformed-JSON XHR fallback throws globally.
 * Keep its path loader so relative images and segment filenames retain their base.
 * This is a bounded extra source read (normally HTTP-cached), never a frame fetch. */
export function LottieFlade({spec}:{spec:Extract<NativeSpec,{type:'lottie'}>}) {
 const ref=useRef<HTMLDivElement|null>(null)
 const [failed,setFailed]=useState(false)
 useEffect(()=>{
  const el=ref.current
  if(!el)return
  const abort=new AbortController()
  let animation:import('lottie-web').AnimationItem|null=null
  setFailed(false)
  const load=async()=>{
   try {
    const response=await fetch(spec.src,{signal:abort.signal})
    if(!response.ok)throw new Error('Animation unavailable')
    const data:unknown=await response.json()
    if(!data||typeof data!=='object'||!Array.isArray((data as {layers?:unknown}).layers))throw new Error('Invalid animation')
    if(abort.signal.aborted)return
    const {default:lottie}=await import('lottie-web')
    if(abort.signal.aborted)return
    animation=lottie.loadAnimation({container:el,renderer:'svg',loop:spec.loop,
     autoplay:!window.matchMedia('(prefers-reduced-motion: reduce)').matches,path:spec.src})
    animation.addEventListener('data_failed',()=>{if(!abort.signal.aborted)setFailed(true)})
   } catch {
    if(!abort.signal.aborted)setFailed(true)
   }
  }
  void load()
  return ()=>{abort.abort();animation?.destroy()}
 },[spec.src,spec.loop])
 return <figure className="native-rich native-lottie" aria-label={spec.title||'Animation'}>
  <Heading title={spec.title}/>
  {failed&&<p className="native-image-afvist" role="status">Animationen kunne ikke indlæses</p>}
  <div ref={ref} className="native-lottie-ramme" hidden={failed}/>
 </figure>
}
