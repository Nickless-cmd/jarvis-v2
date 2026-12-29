import { expect, it } from 'vitest'
import { foldToolResults } from './foldToolResults'
import { initialStreamState, streamReducer } from './streamReducer'
import type { StreamEvent } from './sseProtocol'

const first = 'r:round:1'
const last = 'r:round:2'
const call = (round_key: string) => ({
  type:'tool_use' as const, id:'same', name:'run_code', input:{}, round_key,
})
const result = (round_key:string, content:string) => ({
  type:'tool_result' as const, tool_use_id:'same', status:'done', round_key, content,
  ptc_children:[{tool_use_id:'c1', seq:1, tool:'bash', detail:'Bash', status:'done',
    duration_ms:1, command_preview:'pwd', output_preview:content}],
})
function live() {
  const events: StreamEvent[] = [first,last].map((key,i) => ({
    type:'content_block_start', index:i*2, content_block:call(key),
  }))
  return events.reduce(streamReducer, {...initialStreamState(), activeRunId:'r', aktuelRunde:last})
}
const event = (kind:string, patch:Record<string,unknown> = {}):StreamEvent => ({
  type:'system_event', kind, payload:{run_id:'r', tool_use_id:'same', ...patch},
})

it('restores late results and their PTC children on their own round', () => {
  const history = foldToolResults([call(first),call(last),result(last,'new'),result(first,'old')])
  expect(history).toMatchObject([
    {roundKey:first,result:'old',ptcChildren:[{outputPreview:'old'}]},
    {roundKey:last,result:'new',ptcChildren:[{outputPreview:'new'}]},
  ])
})

it('keeps unmatched results separate and preserves unique legacy matches', () => {
  const history = foldToolResults([call(first),result(last,'different')])
  expect(history).toMatchObject([{status:'running'},{anomali:'uden-kald',result:'different',roundKey:last}])
  expect(foldToolResults([call(first),result('','legacy')])).toMatchObject([{result:'legacy'}])
  expect(foldToolResults([call(first),call(last),result('','unclear')])[2]).toMatchObject({anomali:'uden-kald'})
})

it('applies both wire formats and late round completion to the exact round only', () => {
  let s = live()
  s = streamReducer(s,event('tool_result',{round_key:last,result:'new',status:'ok'}))
  expect(s.blocks[2]).toMatchObject({result:'new',status:'done'})
  s = streamReducer(s,{type:'content_block_start',index:3,content_block:result(first,'old')})
  expect(s.blocks[0]).toMatchObject({result:'old'})
  s = streamReducer(s,event('round_complete',{round_key:first,tool_use_ids:['same']}))
  expect(s.blocks[0]).toMatchObject({roundComplete:true})
  expect(s.blocks[2]).not.toHaveProperty('roundComplete')
  expect(s.blocks[2]).toMatchObject({result:'new'})
})

it('keeps output, working status and completion on the right block across sparse indexes', () => {
  let s=streamReducer(live(),event('tool_output_delta',{round_key:last,seq:1,chunk:'new'}))
  expect(s.blocks[2]).toMatchObject({liveOutput:'new'})
  s=streamReducer(s,event('working_step',{round_key:last,tool_id:'same',status:'done',detail:'Færdig'}))
  expect(s.blocks[2]).toMatchObject({status:'done'})
  expect(s.blocks[0]).toMatchObject({status:'running'})
  s=streamReducer(s,{type:'content_block_start',index:3,content_block:result(last,'second')})
  expect(s.blocks[2]).toMatchObject({result:'second'})
  expect(s.blocks[0]).not.toHaveProperty('result')
})

it('ignores ambiguous, foreign or mismatched updates instead of guessing', () => {
  const s=live()
  for (const e of [
    event('tool_result',{result:'no key'}),event('tool_result',{round_key:'other',result:'wrong'}),
    event('tool_result',{round_key:first,run_id:'another',result:'wrong'}),
    event('tool_output_delta',{seq:2,chunk:'unclear'}),event('round_complete',{tool_use_ids:['same']}),
    event('working_step',{tool_id:'same',status:'done',detail:'unclear'}),
  ]) expect(streamReducer(s,e)).toBe(s)
})
