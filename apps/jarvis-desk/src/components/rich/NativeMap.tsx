import {useRef,useState} from 'react'
import type {NativeSpec} from './parseNativeRich'
import {fitMapView,mapPosition,panMapView,routeMapPaths,visibleMapTiles} from './nativeMapModel'
import type {MapView} from './nativeMapModel'
import '../../styles/native-map.css'

/** Only an explicit local click can mount external tile images. Consent is never persisted. */
export function NativeMap({spec}:{spec:Extract<NativeSpec,{type:'mapview'}>}) {
 const all: [number,number][]=[...spec.points.map(p=>[p.longitude,p.latitude] as [number,number]),...(spec.routeData?.geometry.coordinates??[])]
 const fit=fitMapView(all)
 const [view,setView]=useState<MapView>(fit),[selected,setSelected]=useState(0)
 const [tilesEnabled,setTilesEnabled]=useState(false),[tileError,setTileError]=useState(false)
 const drag=useRef<{x:number;y:number;view:MapView}|null>(null)
 const point=spec.points[Math.min(selected,spec.points.length-1)]
 const polar=all.some(p=>Math.abs(p[1])>85.05112878)
 const native=Boolean((window as unknown as {jarvisDesk?:unknown}).jarvisDesk)
 const move=(dx:number,dy:number)=>setView(v=>panMapView(v,dx,dy))
 const enable=()=>{setTileError(false);setTilesEnabled(true)}
 const tileFailure=()=>{setTileError(true);setTilesEnabled(false)}
 return <section className="native-rich native-mapview" aria-label={spec.title||'Kort og koordinater'}>
  {spec.title&&<h4 className="native-rich-title">{spec.title}</h4>}
  <p>{tilesEnabled?'Kortbaggrund fra OpenStreetMap.':'Koordinatvisning uden kortbaggrund.'} {spec.routeData?'Rutegeometri fra OSRM; bil.':'Ingen dokumenteret rute.'}</p>
  {polar&&<p>Mercator viser kun breddegrader op til ±85,05°. Polare koordinater vises ved projektionens kant; de præcise tal står nedenfor.</p>}
  {!tilesEnabled&&<div className="native-map-consent">
   {tileError&&<p>Kortbaggrunden kunne ikke indlæses. Koordinater og eventuel dokumenteret rute vises stadig.</p>}
   <p>Visning sender det viste kortområde og din IP-adresse til OpenStreetMap. Valget gemmes ikke.</p>
   <button type="button" onClick={enable}>{tileError?'Prøv kortbaggrunden igen':'Vis OpenStreetMap-kort'}</button>
  </div>}
  {tilesEnabled&&<button type="button" onClick={()=>setTilesEnabled(false)}>Skjul kortbaggrund</button>}
  <div data-visual-viewport="map" className="native-map-frame" tabIndex={0} role="group" aria-label="Kortområde; piletaster flytter kortet"
   onKeyDown={e=>{const directions:Record<string,[number,number]>={ArrowLeft:[40,0],ArrowRight:[-40,0],ArrowUp:[0,40],ArrowDown:[0,-40]};const d=directions[e.key];if(d){e.preventDefault();move(...d)}}}
   onPointerDown={e=>{if(e.button!==0)return;drag.current={x:e.clientX,y:e.clientY,view};e.currentTarget.setPointerCapture?.(e.pointerId)}}
   onPointerMove={e=>{if(!drag.current)return;const width=e.currentTarget.getBoundingClientRect().width;if(width<=0)return;setView(panMapView(drag.current.view,(e.clientX-drag.current.x)*300/width,(e.clientY-drag.current.y)*300/width))}}
   onPointerUp={()=>{drag.current=null}} onPointerCancel={()=>{drag.current=null}} onLostPointerCapture={()=>{drag.current=null}}>
   {tilesEnabled&&<div className="native-map-tiles" aria-hidden="true">{visibleMapTiles(view).map(t=><img key={t.key} src={t.url} alt="" draggable={false}
    referrerPolicy={native?'no-referrer':'strict-origin-when-cross-origin'} onError={tileFailure}
    style={{left:`${t.left/3}%`,top:`${t.top/3}%`}}/>)}</div>}
   <svg viewBox="0 0 300 300" className="native-mapview-svg" role="img" aria-label="Geografisk placering; vælg steder i listen nedenfor">
    {spec.routeData&&routeMapPaths(spec.routeData.geometry.coordinates,view).map((path,i)=><polyline key={i} points={path} className="native-mapview-rute" fill="none"/>)}
    {spec.points.map((p,i)=>{const [x,y]=mapPosition(p.longitude,p.latitude,view);return <g key={i}><circle cx={x} cy={y} r={i===selected?6:4} className="native-mapview-pin"/><text x={x} y={y-9} textAnchor="middle" className="native-mapview-label">{i+1}</text></g>})}
   </svg>
   {tilesEnabled&&<small className="native-map-attribution">© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors</small>}
  </div>
  <div className="native-map-controls">
   <button type="button" onClick={()=>setView(v=>({...v,zoom:Math.min(18,v.zoom+1)}))} disabled={view.zoom>=18}>Zoom ind</button>
   <button type="button" onClick={()=>setView(v=>({...v,zoom:Math.max(0,v.zoom-1)}))} disabled={view.zoom<=0}>Zoom ud</button>
   <button type="button" onClick={()=>move(40,0)}>Mod vest</button><button type="button" onClick={()=>move(-40,0)}>Mod øst</button>
   <button type="button" onClick={()=>move(0,40)}>Mod nord</button><button type="button" onClick={()=>move(0,-40)}>Mod syd</button>
   <button type="button" onClick={()=>setView(fit)}>Vis alle steder</button>
  </div>
  <ul className="native-mapview-liste">{spec.points.map((p,i)=><li key={i}><button type="button" aria-pressed={i===selected} onClick={()=>setSelected(i)}>{i+1}. {p.label}</button> <span>{p.latitude}, {p.longitude}</span> <a href={`https://www.openstreetmap.org/?mlat=${p.latitude}&mlon=${p.longitude}#map=16/${p.latitude}/${p.longitude}`} target="_blank" rel="noopener noreferrer">Åbn kort</a></li>)}</ul>
  {point&&<p role="status">{point.label}: {point.latitude}, {point.longitude}{point.address?` · ${point.address}`:''}</p>}
  {spec.routeData&&<p>{spec.routeData.distance_km} km · {spec.routeData.duration_min} min · {spec.routeData.attribution}</p>}
 </section>
}
