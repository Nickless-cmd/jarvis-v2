import { describe, expect, it } from 'vitest'
import type { ContentBlock } from './sseProtocol'
import { deriveChatFlow } from './chatFlowModel'
import { opdel } from './raekkeModel'
import { codeVisibleBlocks } from './codeTurnPresentation'
import { projectRounds } from './roundPresentation'
const text = (value: string, answer = false): Extract<ContentBlock, { type: 'text' }> => ({ type: 'text', text: value, phase: answer ? 'final_answer' : 'commentary', blokId: value })
const tool = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'read_file', input: {}, status: 'done', roundKey: `run:round:${id}` })
describe('owner contract: chronology survives later terminal delivery', () => {
 it.each(['start', 'terminal'])('preserves an authoritative first answer boundary (%s)', marker => {
  const blocks: ContentBlock[] = [text('Opening'),tool('1'),text('Answer A',true),tool('2'),text('New B')]
  for(const b of blocks) if(b.type==='text') { b.code_answer_protocol=1; if(b.text==='Answer A') { if(marker === 'start') b.code_answer_start=true; else b.delivery='terminal' } }
  const appended: ContentBlock[] = [...blocks,{...text('New C',true),delivery:'terminal'}]
  const derive=(v:ContentBlock[])=>deriveChatFlow({blocks:v,finalAnswerStarted:true,status:'working'})
  const before=derive(blocks),after=derive(appended)
  expect(after.segmenter[0]?.nøgle).toBe(before.segmenter[0]?.nøgle)
  expect(after.finalBlocks.filter(b=>b.type==='text').map(b=>b.text)).toEqual(['Answer A','New B','New C'])
  const split=opdel(appended,false,true,true,false)
  expect(split.arbejde.some(e=>e.slags==='mellemsvar'&&e.tekst.includes('Answer A'))).toBe(false)
  expect(split.svar.filter(b=>b.type==='text').map(b=>b.text)).toEqual(['Answer A','New B','New C'])
 })
 it('starts disclosure at the first visible glyph, not at the frontier, without jumping earlier text',()=>{
  const source=[text('Opening'),tool('1'),text('Answer',true)]
  const started=(p:ContentBlock[])=>projectRounds({blocks:source,visibleBlocks:codeVisibleBlocks(source,p),phase:'working'}).answerStarted
  let paced=[{...source[0],text:'O'} as ContentBlock,source[1]!,{...source[2],text:''} as ContentBlock]
  expect(started(paced)).toBe(false)
  paced=[source[0]!,source[1]!,{...source[2],text:''} as ContentBlock]
  expect(started(paced)).toBe(false)
  paced=[source[0]!,source[1]!,{...source[2],text:'A'} as ContentBlock]
  expect(started(paced)).toBe(true)
 })
})
