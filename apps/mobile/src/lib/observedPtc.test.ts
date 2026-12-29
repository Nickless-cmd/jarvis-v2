import { streamReducer, initialStreamState } from './streamReducer'
import { blocksToPersisted } from './blocksToPersisted'
import { ptcResult, ptcSummary } from './observedPtc'
import type { StreamEvent } from './sseProtocol'

const round = {run_id:'m1',round_key:'r1'}
const sys = (kind:string, payload:Record<string,unknown>):StreamEvent => ({type:'system_event',kind,payload})
const parent:StreamEvent = {type:'content_block_start',index:0,
  content_block:{type:'tool_use',id:'p',name:'run_code',round_key:'r1',input:{}}}
const child = (patch:Record<string,unknown> = {}) => sys('ptc_subcall',{
  ...round,parent_tool_use_id:'p',tool_use_id:'a',tool:'bash',detail:'Bash',seq:1,status:'running',...patch,
})
function begin() {
  const started = streamReducer(initialStreamState(),{type:'message_start',message:{
    id:'m1',model:'deepseek',provider:'ollama',lane:'primary',session_id:'s1',usage:{input_tokens:1,output_tokens:0},
  }})
  return streamReducer(streamReducer(started,sys('round_start',round)),parent)
}

it('correlates against the real program and round and consumes no extra block index', () => {
  const state = begin()
  for (const patch of [{round_key:'x'},{run_id:'x'},{parent_tool_use_id:'x'},{seq:0},{seq:65}])
    expect(streamReducer(state,child(patch))).toBe(state)
  const running = streamReducer(state,child())
  expect(streamReducer(running,parent)).toBe(running)
  const closed = streamReducer(running,sys('round_complete',round))
  expect(closed.blocks).toMatchObject([{ptcChildren:[{status:'unknown'}]}])
  expect(streamReducer(closed,child())).toBe(closed)
})

it('preserves actual subcall outcomes, order and gaps after replay, stop and reload', () => {
  const events = [child({seq:3,tool_use_id:'b',status:'error',duration_ms:4}),child(),child(),
    child({status:'done',duration_ms:6}),child({status:'error',duration_ms:7}),
    sys('tool_result',{tool_use_id:'p',status:'ok'}),parent,child({seq:4,tool_use_id:'c'})]
  const state = events.reduce(streamReducer,begin())
  const blocks = blocksToPersisted(state.blocks)
  expect(blocks).toHaveLength(2)
  const ptcChildren = ptcResult(blocks[0]!,blocks)
  expect(ptcChildren).toMatchObject([{seq:1,status:'done'},{seq:3,status:'error'}])
  expect(ptcSummary([{ptcChildren}])).toBe('2 underkald · 1 fejl')
  expect(ptcResult({...blocks[0]!,round_key:'r2'},blocks)).toBeUndefined()
})
