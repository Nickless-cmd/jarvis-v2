import {fireEvent, render, waitFor} from '@testing-library/react'
import {describe, expect, it, vi} from 'vitest'
import {MessageRow} from './MessageRow'
import type {ContentBlock} from '../../lib/sseProtocol'
vi.mock('../../lib/useChatPacedBlocks',()=>({useChatPacedBlocks:(blocks:ContentBlock[])=>blocks}))
const answer:ContentBlock={type:'text',text:'Første svar.',phase:'final_answer',delivery:'terminal',code_answer_protocol:1,blokId:'answer'}
const batch=(n:number,partialJson:string,status:'running'|'done'|'error'='running'):ContentBlock=>({type:'tool_use',id:`batch-${n}`,name:'run_code',input:{},partialJson,status,roundKey:`run:round:${n}`,result:status==='error'?'Batch failed':status==='done'?'ok':undefined})
for(const presentation of ['chat','code'] as const)describe(`${presentation} PTC label only`,()=>{
 const view=(blocks:ContentBlock[],streaming=true)=><MessageRow presentation={presentation} role="assistant" density="compact" blocks={blocks} streaming={streaming} status={streaming?'working':'done'} finalAnswerStarted runId="run" turId="turn" workingStep="Kører code" rundeEtiketter={{'batch-2':'Kontrollerede leverancerne'}}/>
 it('uses the complete description over a generic working step without splitting consecutive batches',async()=>{
  const {container,rerender}=render(view([answer,batch(1,'{"description":"Undersøger')]))
  const line=container.querySelector('.rv-arbejdsrunde')!
  const button=line.querySelector('.rv-arbejdsknap') as HTMLElement
  await waitFor(()=>expect(button).toHaveTextContent('Kører code'))
  expect(button).not.toHaveTextContent('Undersøger')
  fireEvent.click(button)
  rerender(view([answer,batch(1,'{"description":"Undersøger leverancer","code":"')]))
  await waitFor(()=>expect(button).toHaveTextContent('Undersøger leverancer'))
  rerender(view([answer,batch(1,'{"description":"Undersøger leverancer"}','done'),batch(2,'{"description":"Kontrollerer resultater"}')]))
  await waitFor(()=>expect(button).toHaveTextContent('Kontrollerer resultater'))
  expect(container.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(1)
  expect(container.querySelector('.rv-arbejdsrunde')).toBe(line)
  expect(button).toHaveAttribute('aria-expanded','true')
  rerender(view([answer,batch(1,'{}','done'),batch(2,'{"description":"Kontrollerer resultater"}','error')],false))
  await waitFor(()=>expect(button).toHaveTextContent('Kontrollerede leverancerne'))
  await waitFor(()=>expect(line).toHaveTextContent('1 fejlede'))
 })
 it('keeps the semantic summary on reload, and renders descriptions as text',async()=>{
  const done=render(view(JSON.parse(JSON.stringify([answer,batch(2,'{"description":"Gammel aktiv tekst"}','done')])),false))
  expect(done.container.querySelector('.rv-arbejdsknap')).toHaveTextContent('Kontrollerede leverancerne')
  done.unmount()
  const live=render(view([answer,batch(1,JSON.stringify({description:'<img src=x onerror=alert(1)>'}))]))
  await waitFor(()=>expect(live.container.querySelector('.rv-arbejdsknap')).toHaveTextContent('<img src=x onerror=alert(1)>'))
  expect(live.container.querySelector('.rv-arbejdsknap img')).toBeNull()
 })
})
