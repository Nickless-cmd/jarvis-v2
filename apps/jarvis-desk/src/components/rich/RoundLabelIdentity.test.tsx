import { MessageRow } from './MessageRow'
import { render } from '@testing-library/react'
import { expect, it } from 'vitest'
import { BlocksRenderer } from './BlocksRenderer'
import { Arbejdsforloeb } from './Arbejdsforloeb'
import { foldToolResults } from '../../lib/foldToolResults'
import { initialStreamState, streamReducer } from '../../lib/streamReducer'
import type { StreamEvent } from '../../lib/sseProtocol'

const text = ['Start', 'Undersøgte kilden', 'Kontrollerede rettelsen']
const key = (n: number) => 'r:round:' + n
const group = (n: number) => [
  { type:'tool_use', id:'same', name:'read_file', input:{path:'path'+n}, round_key:key(n) },
  { type:'tool_result', tool_use_id:'same', status:'done', content:'OK', round_key:key(n) },
]
const calls = [...group(1), {type:'text', phase:'commentary', text:'Ny undersøgelse.'}, ...group(2)]
const saved = (n: number) => ({
  type:'tool_use_summary', summary:text[n], preceding_tool_use_ids:['same'],
  round_key:key(n), thinking_summary:'Tanke '+n,
})
const stream = (n:number) => ({
  type:'tool_round_label' as const, etiket:text[n]!, tool_use_ids:['same'], run_id:'r',
  round:n, round_key:key(n), tanke_resume:'Tanke '+n,
})
const titles = (node: HTMLElement, selector='.linje-titel') =>
  [...node.querySelectorAll(selector)].map(e => e.textContent)
const start = () => ({...initialStreamState(), activeRunId:'r', blocks:foldToolResults(calls)})

it('binds reversed live labels and thoughts through both event formats', () => {
  const second = streamReducer(start(), {type:'system_event',kind:'tool_round_label',payload:stream(2)})
  const state = streamReducer(second, stream(1))
  const {container} = render(<BlocksRenderer blocks={state.blocks} streaming={false} density="compact"
    rundeEtiketter={state.rundeEtiketter} tankeResumeer={state.tankeResumeer} visTankeResumeer/>)
  expect(titles(container)).toEqual(text.slice(1))
  expect(titles(container,'.tanke-resume')).toEqual(['Tanke 1','Tanke 2'])
  expect(streamReducer(state,stream(1))).toBe(state)
})

it('keeps reversed saved labels with their work lines on reload', () => {
  const blocks = foldToolResults([...calls, saved(2), saved(1)])
  const {container} = render(<Arbejdsforloeb blocks={blocks} streaming={false}/>)
  const lines = titles(container,'.rv-arbejdsknap')
  expect(lines).toHaveLength(2)
  expect(lines[0]).toContain(text[1])
  expect(lines[1]).toContain(text[2])
})

it('ignores malformed and foreign labels', () => {
  const state = start()
  for (const patch of [{run_id:'other'},{round_key:[]},{etiket:{}},{tool_use_ids:'same'}]) {
    const event: StreamEvent = {type:'system_event',kind:'tool_round_label',payload:{...stream(1),...patch}}
    expect(streamReducer(state,event)).toBe(state)
  }
})

it('uses an unkeyed legacy label only with a unique id', () => {
  const old = {...saved(1),round_key:undefined}
  const view = (rows:typeof calls) => <BlocksRenderer blocks={foldToolResults([...rows,old])}
    density="compact" streaming={false} visTankeResumeer/>
  const {container,rerender} = render(view(calls))
  expect(container).not.toHaveTextContent(text[1]!)
  expect(container).not.toHaveTextContent('Tanke 1')
  rerender(view(group(1)))
  expect(container).toHaveTextContent(text[1]!)
  expect(container).toHaveTextContent('Tanke 1')
})

it.each(['chat','code'] as const)('%s places a late saved label after the correct answer', presentation => {
  const answer = (n: number) => ({type:'text', text:'Svar '+n, phase:'final_answer', code_answer_protocol:1,
    delivery:'terminal', blok_id:'answer'+n, round_key:key(n)})
  const rows = [answer(0), ...group(1), answer(1), ...group(2)]
  const view = (summaries: Record<string, unknown>[]) => <MessageRow presentation={presentation} role="assistant"
    density="compact" streaming={false} status="done" finalAnswerStarted runId="r" turId="turn"
    blocks={foldToolResults([...rows,...summaries])}/>
  const {container,rerender} = render(view([saved(2),saved(1)]))
  const lines = titles(container,'.rv-arbejdsknap')
  expect(lines).toHaveLength(2)
  expect(lines[0]).toContain(text[1])
  expect(lines[1]).toContain(text[2])
  rerender(view([{...saved(1),round_key:undefined}]))
  expect(titles(container,'.rv-arbejdsknap').join(' ')).not.toContain(text[1])
})

it('preserves independent summary-only and thought-only updates for one call', () => {
  const s = streamReducer(start(), {...stream(1),tanke_resume:undefined})
  const done = streamReducer(s, {...stream(1),etiket:''})
  const {container} = render(<BlocksRenderer blocks={done.blocks} streaming={false} density="compact"
    rundeEtiketter={done.rundeEtiketter} tankeResumeer={done.tankeResumeer} visTankeResumeer/>)
  expect(titles(container)[0]).toEqual(text[1])
  expect(titles(container)[1]).not.toEqual(text[1])
  expect(titles(container,'.tanke-resume')).toEqual(['Tanke 1'])
})
