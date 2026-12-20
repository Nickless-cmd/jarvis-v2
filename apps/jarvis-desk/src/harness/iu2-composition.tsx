import { createRoot } from 'react-dom/client'
import { useState } from 'react'
import '../styles/tokens.css'
import '../styles/app.css'
import '../styles/chat-reading.css'
import '../styles/raekkevisning.css'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import report from '../../../../docs/analysis/iu2-s1s4/report-fixture.json'
import centralReport from '../../../../docs/analysis/iu2-s1s4/report-central-snapshot.json'
declare const __BUILD_ID__: string
const params = new URLSearchParams(location.search)
const mode = params.get('mode') === 'code' ? 'code' : 'chat'
const stress = params.get('sample') === 'tabs'
const tabs = {type:'tabs',title:'Lange fanenavne og lokal tilstand',tabs:[
 {label:'Kapacitetskontrol'.repeat(3),children:[{type:'checklist',title:'Lokal kontrol',items:[{label:'Kontrolleret uden modelkald',checked:false}]}]},
 {label:'Datagrundlag',children:[{type:'box',children:[{type:'callout',body:'Dokumentationsgrundlag'.repeat(10)}]}]},
]}
const central = params.get('sample') === 'central'
const sample = stress ? tabs : central ? centralReport : report
function Demo() {
 const [shown, setShown] = useState(true)
 return <SettingsProvider><main style={{maxWidth:1000, margin:'24px auto', padding:16}}>
 <h1>Intelligent UI · S1/S4</h1>
 <p>Isoleret klientprøve · {central ? 'Centralen + git, læst snapshot' : 'syntetiske data'} · ingen serverhandlinger · {mode === 'chat' ? 'Chat' : 'Code'} · build {__BUILD_ID__}</p>
 <p><a href="?mode=chat">Chat</a> · <a href="?mode=code">Code</a> · <a href={`?mode=${mode}&sample=tabs`}>Faner og lokal kontrol</a> · <a href={`?mode=${mode}&sample=central`}>Centralen + git</a></p>
 <button onClick={()=>setShown(!shown)}>Vis/skjul prøve</button>
 <div className="chatview" style={{display:shown?'block':'none'}}>
 <MessageRow role="user" density="full" streaming={false} blocks={[{type:'text',text:'Hvordan hænger kapacitet, belastning og datagrundlag sammen?'}]} presentation={mode}/>
 <MessageRow role="assistant" density="full" streaming={false} status="done" finalAnswerStarted presentation={mode}
 sessionId="iu2-fixture" beskedId="iu2-report" runId="iu2-fixture-run"
 blocks={[{type:'text',phase:'final_answer',text:(central ? '230 af 321 cacheposter er levende; 91 er udløbne. Fordelingen er et læst snapshot, ikke en tidsserie.' : stress ? 'Faneskift og kontrol foregår lokalt.' : 'Der er 40 GiB ledig kapacitet i dette syntetiske eksempel.')+'\n\n```jarvis-ui\n'+JSON.stringify(sample)+'\n```\n\n'+(central ? 'Snapshot fra Centralen / infrastructure og git på accepteret baseline. Ingen serverændringer eller modelkald.' : 'Tallene er en offline fixture, ikke en aflæsning af din server.')}]} />
 </div></main></SettingsProvider>
}
createRoot(document.getElementById('root')!).render(<Demo />)
