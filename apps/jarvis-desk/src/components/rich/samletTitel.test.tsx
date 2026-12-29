import { fireEvent, render } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { Arbejdsforloeb } from './Arbejdsforloeb'
import { samletTitel } from './samletTitel'

type Tool = Extract<ContentBlock, {type:'tool_use'}>
const child = (seq:number, commandPreview:string, outputPreview=''): PtcChild => ({
  id: 'tool-'+seq, seq, commandPreview, outputPreview, tool:'bash', detail:'Bash', status:'done', exitCode:0,
})
const batch = (id:string, ...ptcChildren:PtcChild[]):Tool => ({
  type:'tool_use', name:'run_code', id, roundKey:'run:round:'+id, status:'done',
  input:{description:'Tjekker mappen', code:'PRIVATE'}, ptcChildren, result:'ok',
})
const direct: Tool = {type:'tool_use', name:'operator_bash', id:'D', roundKey:'run:round:2',
  input:{command:'ls -la ./work'}, status:'done', result:'ok'}
function view(blocks: ContentBlock[], rundeEtiketter: Record<string,string> = {}) {
  return <Arbejdsforloeb streaming={false} blocks={blocks} rundeEtiketter={rundeEtiketter}/>
}

it('covers every purpose across batches and direct commands even after a late, partial label', () => {
  const blocks = [batch('1', child(1,'git status'), child(2,'pgrep -af job','NO_PROC')),
    batch('2', child(1,'tail -6 pilot.log'),child(2,'tail -5 other.log')), direct]
  const {container,rerender} = render(view(blocks))
  const line = container.querySelector('.rv-arbejdsknap')!
  const title = 'Tjekkede Git-status, proces, log og mappe'
  expect(line).toHaveTextContent(title)
  fireEvent.click(line)
  rerender(view(blocks, {D:'Tjekkede mappen'}))
  expect(container.querySelector('.rv-arbejdsknap')).toBe(line)
  expect(line).toHaveTextContent(title)
  expect(line).toHaveAttribute('aria-expanded','true')
  expect(line).not.toHaveTextContent(/PRIVATE|NO_PROC|underkald|\d/)
  const full = 'Undersøgte Git-status, proces, log og mappe'
  rerender(view(blocks, {'1':full,'2':full,D:full}))
  expect(line).toHaveTextContent(full)
})

it('makes no process guarantee from a start, arbitrary output, stale result or failed check', () => {
  const a=child(1,'cd work && nohup python3 run.py & echo started $!', 'started 12')
  const b=child(2,"sleep 3; pgrep -af 'pilot' || echo NO_PROC", '761612 python3 pilot.py')
  const {container,rerender}=render(view([batch('1',a)]))
  const line=container.querySelector('.rv-arbejdsknap')!
  expect(line).toHaveTextContent('Forsøgte at starte en proces')
  rerender(view([batch('1',a,b)]))
  expect(line).toHaveTextContent('Forsøgte at starte en proces og fandt en kørende proces')
  for (const change of [{exitCode:1},{previewTruncated:true},{outputPreview:'NO_PROC'},
    {outputPreview:'started 12'},{commandPreview:'echo 123; pgrep -af pilot'},{status:'unknown' as const}]) {
    rerender(view([batch('1',a,{...b,...change})],{'1':'Bekræftede, at processen kører'}))
    expect(line).not.toHaveTextContent(/bekræftede|fandt en kørende/i)
  }
})

it('preserves partial failure, rejection, cancellation and missing results without exposing commands', () => {
  const a=child(1,'git status TOKEN=PRIVATE')
  const b=child(2,'ls')
  const {container,rerender}=render(view([batch('1',a,{...b,exitCode:1})]))
  const line=container.querySelector('.rv-arbejdsknap')!
  for(const [change,term] of [
    [{exitCode:1},'fejl'],[{status:'error',failureReason:'denied'},'afvist'],
    [{status:'error',failureReason:'cancelled'},'afbrudt'],[{status:'unknown'},'uafklaret'],
  ] as const){
    rerender(view([batch('1',a,{...b,...change})],{'1':'Tjekkede Git-status og mappe'}))
    expect(line).toHaveTextContent('Git-status')
    expect(line).toHaveTextContent(new RegExp(term,'i'))
    expect(line).not.toHaveTextContent(/PRIVATE|underkald|\d/)
  }
})

it('keeps script attempts opaque and includes a non-shell sibling and a failed parent', () => {
  const b=batch('1',child(1,'echo PRIVATE && pgrep -af test','321 test'))
  const {container}=render(view([{...b, status:'error'}, {...direct,name:'read_file'}]))
  const line=container.querySelector('.rv-arbejdsknap')!
  expect(line).toHaveTextContent(/filindhold.*kommando.*fejl ved program/i)
  expect(line).not.toHaveTextContent(/PRIVATE|proces|321/)
})

it.each(['bash', 'operator_bash'])('uses the same process evidence for direct %s and PTC', name => {
  const cmd = "pgrep -af 'pilot' || echo NO_PROC"
  const probe = {...direct, name, input:{}, partialJson:JSON.stringify({cmd}),
    result:JSON.stringify({result:{exit_code:0, stdout:'761612 python3 pilot.py'}})}
  const start = batch('A',child(1,'nohup python3 pilot.py & echo started $!','started 12'))
  const {container,rerender}=render(view([start,probe]))
  const line=container.querySelector('.rv-arbejdsknap')!
  expect(line).toHaveTextContent('Forsøgte at starte en proces og fandt en kørende proces')
  for (const change of [
    {resultAfkortet:true}, {result:'761612 python3 pilot.py'},
    {result:JSON.stringify({stdout:'761612 python3 pilot.py',exit_code:1})},
    {result:JSON.stringify({stdout:'NO_PROC',exit_code:0})},
    {result:JSON.stringify({stdout:'761612 python3 pilot.py',exit_code:0,truncated:true})},
  ]) {
    rerender(view([start,{...probe,...change}]))
    expect(line).not.toHaveTextContent(/fandt en kørende|761612|pilot/)
  }
})

it('recognises a script without presenting its source as separate observed actions', () => {
  const code = "python3 - <<'PY'\nprint('PRIVATE git status')\nPY"
  const script = {...direct, input:{command:'bash ./PRIVATE.sh'}}
  const {container,rerender}=render(view([batch('A',child(1,code)),script]))
  const line=container.querySelector('.rv-arbejdsknap')!
  expect(line).toHaveTextContent('Kørte flere scripts')
  expect(line).not.toHaveTextContent(/PRIVATE|Git-status/)
  rerender(view([batch('A',child(1,'git status && python3 PRIVATE.py')), {...script,status:'error'}]))
  expect(line).toHaveTextContent('Kørte en kommando · fejl ved script')
  expect(line).not.toHaveTextContent(/Git-status|PRIVATE/)
})

it('distinguishes replay from reuse of a tool id in another round', () => {
  const cmd = batch('A', child(1, 'echo PRIVATE'))
  expect(samletTitel([cmd, cmd], {})).toBe('Kørte en kommando')
  const later = {...cmd, roundKey:'another-round'}
  expect(samletTitel([cmd, later], {})).toBe('Kørte flere kommandoer')
  const failed = {...later,ptcChildren:[{...child(1,'echo PRIVATE'),exitCode:1}]}
  expect(samletTitel([cmd, failed], {})).toBe('Kørte en kommando · fejl ved kommando')
})

it('counts only successful distinct scripts and keeps failure visible', () => {
  const script = child(1, "python3 -c 'print(1)'")
  const second = child(2, "bash -lc 'echo two'")
  const failed = {...child(3, 'bash -c false'),exitCode:1}
  expect(samletTitel([batch('A',script,failed)], {})).toBe('Kørte et script · fejl ved script')
  expect(samletTitel([batch('A',script,second,failed)], {})).toBe('Kørte flere scripts · fejl ved script')
})

it('keeps an expanded result with its round when an earlier batch arrives late', () => {
  const anchor = batch('anchor',child(1,'git status'))
  const newest = batch('shared', child(1,'pwd','newest-result'))
  const older = {...batch('shared',child(1,'pwd','older-result')), roundKey:'older'}
  const {container,rerender} = render(view([anchor,newest]))
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  const rows = () => container.querySelectorAll('.rv-kald-trin')
  fireEvent.click(rows()[1]!)
  expect(container).toHaveTextContent('newest-result')
  rerender(view([anchor,older,newest]))
  expect(rows()).toHaveLength(3)
  expect(rows()[1]).toHaveAttribute('aria-expanded','false')
  expect(rows()[2]).toHaveAttribute('aria-expanded','true')
  expect(container).toHaveTextContent('newest-result')
  expect(container).not.toHaveTextContent('older-result')
})
