import { act, fireEvent, render, renderHook, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { initialStreamState, streamReducer } from '../../lib/streamReducer'
import { MessageRow } from './MessageRow'
import { useBashTitel } from './useBashTitel'

type Kald = Extract<ContentBlock, {type: 'tool_use'}>
const start: Kald = { type: 'tool_use', name: 'bash', id: 'B', status: 'running',
  input: {command: 'git status && ls'}, roundKey: 'r:round:1' }

it('waits for execution evidence and treats a successful compound command as one observation', () => {
  const {result, rerender} = renderHook((b: Kald) => useBashTitel([b], true, 50, ''), {initialProps: start})
  expect(result.current).toBeUndefined()
  rerender({...start, status:'done'})
  expect(result.current).toBeUndefined()
  const done: Kald = {...start, status:'done', result:'ok'}
  rerender(done)
  expect(result.current?.tekst).toBe('Tjek ændringer i Git')
  act(() => result.current?.videre?.())
  expect(result.current?.tekst).toBe('git status && ls')
  act(() => result.current?.videre?.())
  rerender({...done})
  expect(result.current).toBeUndefined()
})

it('rejects failures, history, incomplete input, missing ids and stale results', () => {
  const done: Kald = {...start, status:'done', result:'ok'}
  const {result, rerender} = renderHook((b: Kald) => useBashTitel([b], true, 50, ''), {initialProps: done})
  expect(result.current).toBeUndefined()
  const blocked: Kald[] = [
    {...start, id:'', liveOutputSeq:1},
    {...start, input:{}, liveOutputSeq:1, partialJson:'{"command":"git log","other":'},
    {...start, input:{}, liveOutputSeq:1, partialJson:'{"private":{"command":"ls"}}'},
    {...done, id:'denied', status:'error'}, {...done, id:'nonzero', result:'{"exit_code":1}'},
    {...done, id:'closed', roundComplete:true}, {...done, id:'card', registeredPresentation:true},
  ]
  for (const b of blocked) {
    rerender(b)
    expect(result.current).toBeUndefined()
  }
})

it('keeps the description with its own call across direct and PTC siblings', () => {
  const ptc: Kald = {...start, name:'run_code', id:'P', input:{description:'Læs version'},
    ptcChildren:[{id:'B', seq:1, tool:'bash', status:'running', detail:'Bash', commandPreview:'node -v'}]}
  const direct: Kald = {...start, liveOutputSeq:1, input:{cmd:'pwd',description:'Læs placering'}}
  const {result} = renderHook(() => useBashTitel([direct,ptc],true,40,''))
  for (const text of ['Læs placering','pwd','Læs version','node -v']) {
    expect(result.current?.tekst).toBe(text)
    act(() => result.current?.videre?.())
  }
})

it.each(['bash','operator_bash'])('follows %s through SSE and keeps the masked command available after completion', async name => {
  const key = start.roundKey!
  let s = streamReducer({...initialStreamState(), status:'working', activeRunId:'r', aktuelRunde:key},
    {type:'content_block_start', index:0, content_block:{type:'tool_use', id:'B', name, input:{}, round_key:key}})
  s = streamReducer(s,{type:'content_block_delta', index:0, delta:{type:'input_json_delta',
    partial_json:JSON.stringify({description:'Tjek projektet', command:'git status TOKEN=PRIVATE', hidden:'PRIVATE'})}})
  const view = () => <MessageRow blocks={s.blocks} presentation="code" streaming role="assistant"
    status="working" density="compact" runId="r" turId="turn" />
  const {container, rerender} = render(view())
  const line = container.querySelector('.rv-arbejdsknap')!
  const output = (run_id: string) => {
    s = streamReducer(s, {type:'system_event',kind:'tool_output_delta',payload:{run_id,tool_use_id:'B',seq:1,chunk:'OK'}})
    rerender(view())
  }
  output('other')
  await waitFor(() => expect(line).toHaveTextContent('Tjek projektet'))
  expect(line.querySelector('.rv-live-kommando')).toBeNull()
  output('r')
  await waitFor(() => expect(line).toHaveTextContent('git status TOKEN=[skjult]'), {timeout:2400})
  s = streamReducer(s,{type:'system_event',kind:'tool_result',payload:{tool_use_id:'B',status:'done',result:'OK'}})
  rerender(view())
  fireEvent.click(line)
  fireEvent.click(container.querySelector('.rv-kald-trin')!)
  expect(container.querySelector('.rv-kh')).toHaveTextContent('git status TOKEN=[skjult]')
  expect(container.innerHTML).not.toContain('PRIVATE')
  expect(container.querySelector('.rv-arbejdsknap')).toBe(line)
})
