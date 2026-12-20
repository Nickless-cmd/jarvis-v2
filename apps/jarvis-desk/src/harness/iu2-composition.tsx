import { createRoot } from 'react-dom/client'
import { useState } from 'react'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/chat-reading.css'
import '../styles/raekkevisning.css'
// The production App imports the same stylesheet; fixtures must include its fonts/layout.
import 'katex/dist/katex.min.css'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import report from '../../../../docs/analysis/iu2-s1s4/report-fixture.json'
import centralReport from '../../../../docs/analysis/iu2-s1s4/report-central-snapshot.json'
import capacity from '../../../../docs/analysis/iu2-s1s4/capacity-shared.json'
import mapSource from '../../../../docs/analysis/iu2-s1s4/map-source-snapshot.json'
declare const __BUILD_ID__: string
const params = new URLSearchParams(location.search)
const mode = params.get('mode') === 'code' ? 'code' : 'chat'
const stress = params.get('sample') === 'tabs'
const tabs = {type:'tabs',title:'Lange fanenavne og lokal tilstand',tabs:[
 {label:'Kapacitetskontrol'.repeat(3),children:[{type:'checklist',title:'Lokal kontrol',items:[{label:'Kontrolleret uden modelkald',checked:false}]}]},
 {label:'Datagrundlag',children:[{type:'box',children:[{type:'callout',body:'Dokumentationsgrundlag'.repeat(10)}]}]},
]}
const central = params.get('sample') === 'central'
const pixel = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aap0AAAAASUVORK5CYII='
const charts = {type:'box',title:'Synthetic chart matrix — offline fixtures, not measurements',retning:'grid',children:[
 {type:'chart',title:'Category line · missing Tuesday',kind:'line',xLabels:['Mon','Tue','Wed','Thu'],series:[{name:'Measured fixture',values:[2,null,6,3]},{name:'Comparison fixture',values:[1,3,4,2]}],yAxis:{unit:'GiB',count:true},referenceBands:[{from:2,to:4,label:'Synthetic reference'}]},
 {type:'chart',title:'Grouped negative/zero bars',kind:'bar',labels:['Negative','Positive','Zero'],series:[{name:'A',values:[-4,6,0]},{name:'B',values:[-2,3,0]}],yAxis:{unit:'units',count:true}},
 {type:'chart',title:'Signed stacked bars',kind:'bar',mode:'stacked',labels:['Negative','Positive'],series:[{name:'A',values:[-2,4]},{name:'B',values:[-3,6]}],yAxis:{count:true}},
 {type:'chart',title:'Numeric scatter · unequal spacing',kind:'scatter',xAxis:{type:'number',values:[0,1,10],unit:'seconds'},series:[{name:'Fixture',values:[1,3,2]}]},
 {type:'chart',title:'Date axis · missing middle point',kind:'line',xAxis:{type:'date',values:['2026-01-01','2026-01-02','2026-01-11']},series:[{name:'Fixture',values:[2,null,6]}]},
 {type:'chart',title:'Pie · zero and positive sectors',kind:'pie',labels:['Zero','Two','Three'],series:[{name:'Fixture distribution',values:[0,2,3]}]},
]}
const media = {type:'box',title:'Synthetic local media and learning fixtures',retning:'grid',children:[
 {type:'image',title:'Local image fixture',src:pixel,alt:'Synthetic single-pixel image',caption:'Local data URI; no remote image.'},
 {type:'image',title:'Deliberately invalid image fixture',src:'data:image/png;base64,AAAA',alt:'Intentional decode failure',caption:'Tests error/retry frame stability.'},
 {type:'carousel',title:'Local gallery fixture',items:[{label:'First synthetic slide',src:pixel},{label:'Second synthetic slide',src:pixel}]},
 {type:'flashcard',title:'Local learning fixture',cards:[{front:'What is 32 minus 24?',back:'8 GiB'},{front:'What is 64 minus 24?',back:'40 GiB'}]},
]}
const places = [{label:'Synthetic A',latitude:55,longitude:10},{label:'Synthetic B',latitude:55.01,longitude:10.01}]
const maps = {type:'box',title:'Synthetic coordinate fixtures — no provider request',retning:'grid',children:[
 {type:'mapview',title:'Coordinates only · no documented route',points:places,route:['Synthetic A','Synthetic B']},
 {type:'mapview',title:'Mock OSRM response · synthetic geometry, NOT a real route',points:places,routeData:{provider:'osrm',profile:'driving',geometry_status:'available',attribution:'SYNTHETIC TEST FIXTURE — OSRM-shaped response; no live provider call',distance_km:1.25,duration_min:2,geometry:{type:'LineString',coordinates:[[10,55],[10.005,55.003],[10.01,55.01]]}}},
]}
const sampleName = params.get('sample') || 'report'
const samples: Record<string, unknown> = {tabs,central:centralReport,report,capacity,charts,media,maps,'map-source':mapSource}
const sample = samples[sampleName] ?? report
const math = String.raw`Synthetic math fixture, not a model answer. Inline $E=mc^2$ and $32-24=8$.

Display:

$$
\frac{64-24}{64}=0.625
$$

Undefined domain is explicit: $f(x)=1/x,\quad x\ne0$.

Malformed expression, expected readable error fallback: $\frac{1}{$.

Text equivalent: 64 minus 24 divided by 64 equals 0.625; 1/x is undefined at x=0.`
const answer = sampleName === 'math' ? math : sampleName === 'map-source' ? 'Saved read-only OSRM provider snapshot. Public Copenhagen coordinates; observed 2026-12-20. No new provider request is made by this fixture.\n\n```jarvis-ui\n'+JSON.stringify(mapSource)+'\n```' : (central ? '230 af 321 cacheposter er levende; 91 er udløbne. Fordelingen er et læst snapshot, ikke en tidsserie.' : stress ? 'Faneskift og kontrol foregår lokalt.' : sampleName === 'report' ? 'Der er 40 GiB ledig kapacitet i dette syntetiske eksempel.' : 'Synthetic offline fixture — local interactions only. These values and media are not live measurements.')+'\n\n```jarvis-ui\n'+JSON.stringify(sample)+'\n```\n\n'+(central ? 'Snapshot fra Centralen / infrastructure og git på accepteret baseline. Ingen serverændringer eller modelkald.' : 'Tallene er en offline fixture, ikke en aflæsning af din server.')
function Demo() {
 const [shown, setShown] = useState(true)
 return <SettingsProvider><style>{'html, body, #root { height: auto; min-height: 100%; overflow: visible; }'}</style><main style={{maxWidth:1000, margin:'24px auto', padding:16}}>
 <h1>Intelligent UI · klientprøve</h1>
 <p>Isoleret klientprøve · {central ? 'Centralen + git, læst snapshot' : sampleName === 'map-source' ? 'OSRM, læst snapshot af offentlige koordinater' : 'syntetiske data'} · ingen serverhandlinger · {mode === 'chat' ? 'Chat' : 'Code'} · build {__BUILD_ID__}</p>
 <p><a href="?mode=chat">Chat</a> · <a href="?mode=code">Code</a> · <a href={`?mode=${mode}&sample=tabs`}>Faner og lokal kontrol</a> · <a href={`?mode=${mode}&sample=central`}>Centralen + git</a></p>
 <p>{['capacity','charts','media','maps','map-source','math'].map(name=><a key={name} href={`?mode=${mode}&sample=${name}`} style={{marginRight:12}}>{name}</a>)}</p>
 <button onClick={()=>setShown(!shown)}>Vis/skjul prøve</button>
 <div className="chatview" style={{display:shown?'block':'none'}}>
 <MessageRow role="user" density="full" streaming={false} blocks={[{type:'text',text:'Hvordan hænger kapacitet, belastning og datagrundlag sammen?'}]} presentation={mode}/>
 <MessageRow role="assistant" density="full" streaming={false} status="done" finalAnswerStarted presentation={mode}
 sessionId="iu2-fixture" beskedId="iu2-report" runId="iu2-fixture-run"
 blocks={[{type:'text',phase:'final_answer',text:answer}]} />
 </div></main></SettingsProvider>
}
createRoot(document.getElementById('root')!).render(<Demo />)
