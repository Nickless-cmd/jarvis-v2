import { act, fireEvent, render, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'
import { SettingsProvider } from '../../contexts/SettingsContext'

const pacing = vi.hoisted(() => ({ shown: [] as ContentBlock[] }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => pacing.shown }))

it.each(['chat', 'code'] as const)('viser tiden på den aktive arbejdsrunde i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'clock-tool', name: 'read_file', input: {}, status: 'running' }
  pacing.shown = [tool]
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming status="working" blocks={[tool]} runId={`clock-${presentation}`} varighedSekunder={65} />)
  expect(container.querySelector('[data-round-state="active"] .rv-rundeur [role="timer"]'))
    .toHaveAttribute('aria-label', '1m 5s')
})

it('bruger Code-rækkens forløbne tid når starttid ikke er tilgængelig', () => {
  const tool: ContentBlock = { type: 'tool_use', id: 'elapsed-tool', name: 'read_file', input: {}, status: 'running' }
  pacing.shown = [tool]
  const { container, rerender } = render(<MessageRow role="assistant" presentation="code" density="compact"
    streaming status="working" blocks={[tool]} runId="elapsed-code" elapsedMs={65000} />)
  expect(container.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 5s')
  rerender(<MessageRow role="assistant" presentation="code" density="compact"
    streaming status="working" blocks={[tool]} runId="elapsed-code" elapsedMs={66000} />)
  expect(container.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 6s')
})

it.each(['chat', 'code'] as const)('fryser rundens ur ved synlig overdragelse i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'clock-transfer', name: 'read_file', input: {}, status: 'done' }
  const synthesis: ContentBlock = { type: 'text', text: 'S', phase: 'commentary', blokId: 'clock-synthesis' }
  pacing.shown = [tool]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `clock-transfer-${presentation}` }
  const { container, rerender } = render(<MessageRow {...props} blocks={[tool]} elapsedMs={65000} />)
  const round = container.querySelector('[data-code-round]')!
  expect(round.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 5s')
  pacing.shown = [tool, synthesis]
  rerender(<MessageRow {...props} blocks={[tool, synthesis]} elapsedMs={66000} />)
  expect(round.querySelector('.rv-rundeur [role="timer"]')).toHaveAttribute('aria-label', '1m 5s')
})

it.each(['chat', 'code'] as const)('viser ikke et working step fra en anden runde i %s', async presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'step-tool', name: 'read_file', input: { path: 'report.txt' }, status: 'running', roundKey: 'run:round:1' }
  pacing.shown = [tool]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `step-${presentation}`, blocks: [tool] }
  const { container, rerender } = render(<MessageRow {...props} workingStep="Læser rapporten" workingStepRunde="run:round:1" />)
  await waitFor(() => expect(container.querySelector('[data-code-round]')).toHaveTextContent('Læser rapporten'))
  rerender(<MessageRow {...props} workingStep="Et forsinket fremmed trin" workingStepRunde="run:round:2" />)
  expect(container.querySelector('[data-code-round]')).not.toHaveTextContent('Et forsinket fremmed trin')
})

it.each(['chat', 'code'] as const)('bevarer en gemt rundeopsummering efter svargrænsen i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'summarized-tool', name: 'read_file', input: { path: 'report.txt' }, status: 'done' }
  const answer: ContentBlock = { type: 'text', text: 'Svar', phase: 'final_answer', code_answer_start: true, blokId: 'summary-answer' }
  const summary: ContentBlock = { type: 'tool_use_summary', summary: 'Gennemgik rapporten', preceding_tool_use_ids: ['summarized-tool'] }
  const blocks = [tool, answer, summary]
  pacing.shown = blocks
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming={false} status="done" blocks={blocks} runId={`summary-${presentation}`} />)
  expect(container.querySelector('.rv-arbejdsknap')).toHaveTextContent('Gennemgik rapporten')
})

it.each(['chat', 'code'] as const)('bevarer turhovedets position når arbejdet åbnes i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'scroll-tool', name: 'read_file', input: {}, status: 'done' }
  const answer: ContentBlock = { type: 'text', text: 'Svar', phase: 'final_answer', code_answer_start: true, blokId: 'scroll-answer' }
  const blocks = [tool, answer]
  pacing.shown = blocks
  const { container } = render(<div className="transcript"><MessageRow role="assistant" presentation={presentation} density="compact"
    streaming={false} status="done" blocks={blocks} runId={`scroll-${presentation}`} /></div>)
  const scroller = container.querySelector('.transcript') as HTMLElement
  const head = container.querySelector('.rv-tur') as HTMLButtonElement
  scroller.scrollTop = 400
  head.getBoundingClientRect = () => ({ top: head.getAttribute('aria-expanded') === 'true' ? -150 : 250 }) as DOMRect
  fireEvent.click(head)
  expect(head).toHaveAttribute('aria-expanded', 'true')
  expect(scroller.scrollTop).toBe(0)
})

it.each(['chat', 'code'] as const)('bevarer en synlig synteses node når første kald ankommer i %s', presentation => {
  const synthesis: ContentBlock = { type: 'text', text: 'Jeg undersøger sagen.', phase: 'commentary', blokId: 'first-commentary', roundKey: 'run:round:0' }
  const tool: ContentBlock = { type: 'tool_use', id: 'first-tool', name: 'read_file', input: {}, status: 'running', roundKey: 'run:round:0' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `commentary-node-${presentation}` }
  pacing.shown = [synthesis]
  const { container, rerender } = render(<MessageRow {...props} blocks={[synthesis]} />)
  const node = container.querySelector('.rv-mellem p')
  expect(node).toHaveTextContent('Jeg undersøger sagen.')
  pacing.shown = [synthesis, tool]
  rerender(<MessageRow {...props} blocks={[synthesis, tool]} />)
  expect(container.querySelector('.rv-mellem p')).toBe(node)
})

it.each(['chat', 'code'] as const)('bevarer skill-detaljerne i arbejdsrunden i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'skill-tool', name: 'skill_gate', input: {}, status: 'done', result: JSON.stringify({
    gate_result: 'invoked', skill_name: 'xlsx', score: 0.82, mode: 'auto_use', instructions_full_length: 4213,
    all_matches: [{ name: 'xlsx', score: 0.82 }, { name: 'csv', score: 0.4 }],
  }) }
  pacing.shown = [tool]
  const { container, getByRole, getByText } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming status="working" blocks={[tool]} runId={`skill-${presentation}`} />)
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  fireEvent.click(getByRole('button', { name: /Skill-gate: xlsx/ }))
  expect(getByText('csv')).toBeVisible()
})

it.each(['chat', 'code'] as const)('bevarer tidlig syntese når en før-svar-publicering frigives i %s', presentation => {
  const first: ContentBlock = { type: 'tool_use', id: 'publish-first', name: 'publish_file', input: {}, status: 'done' }
  const image: ContentBlock = { type: 'image', src: 'data:image/png;base64,AAAA', filename: 'published.png', delivery: 'published', kilde: 'published', tool_use_id: 'publish-first' }
  const synthesis: ContentBlock = { type: 'text', text: 'Tidlig syntese', phase: 'commentary', code_answer_protocol: 1, blokId: 'published-synthesis' }
  const second: ContentBlock = { type: 'tool_use', id: 'after-publish', name: 'read_file', input: {}, status: 'done' }
  const answer: ContentBlock = { type: 'text', text: 'Svar', phase: 'final_answer', code_answer_start: true, blokId: 'published-answer' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `published-synthesis-${presentation}` }
  const before = [first, image, synthesis, second]
  pacing.shown = before
  const { container, rerender } = render(<SettingsProvider><MessageRow {...props} blocks={before} /></SettingsProvider>)
  const node = container.querySelector('.rv-mellem p')
  expect(node).toHaveTextContent('Tidlig syntese')
  pacing.shown = [...before, answer]
  rerender(<SettingsProvider><MessageRow {...props} blocks={[...before, answer]} /></SettingsProvider>)
  expect(container.querySelector('.chat-flow-gruppe .rv-mellem p')).toBe(node)
  expect(container.querySelector('.chat-flow-answer')).not.toHaveTextContent('Tidlig syntese')
})

it.each(['chat', 'code'] as const)('viser fortsat arbejde i samme runde efter en synlig syntese i %s', presentation => {
  const thought: ContentBlock = { type: 'thinking', thinking: 'Kontrollerer', blokId: 'continued-thought', roundKey: 'run:round:0' }
  const synthesis: ContentBlock = { type: 'text', text: 'Mellemregning', phase: 'commentary', blokId: 'continued-synthesis', roundKey: 'run:round:0' }
  const tool: ContentBlock = { type: 'tool_use', id: 'continued-tool', name: 'read_file', input: {}, status: 'running', roundKey: 'run:round:0' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `continued-round-${presentation}` }
  pacing.shown = [thought]
  const { container, rerender } = render(<MessageRow {...props} blocks={[thought]} />)
  const round = container.querySelector('[data-code-round]')!
  expect(round).toHaveAttribute('data-round-state', 'active')
  pacing.shown = [thought, synthesis]
  rerender(<MessageRow {...props} blocks={[thought, synthesis]} />)
  expect(round).not.toHaveAttribute('data-round-state', 'active')
  pacing.shown = [thought, synthesis, tool]
  rerender(<MessageRow {...props} blocks={[thought, synthesis, tool]} />)
  expect(container.querySelector('[data-code-round]')).toBe(round)
  expect(container.querySelectorAll('[data-round-state="active"]')).toHaveLength(1)
  expect(round).toHaveAttribute('data-round-state', 'active')
})

it.each(['chat', 'code'] as const)('bevarer en lang syntese mens den næste endnu er tom i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'long-tool', name: 'read_file', input: {}, status: 'done' }
  const synthesis: ContentBlock = { type: 'text', text: 'En lang syntese '.repeat(40), phase: 'commentary', blokId: 'long-synthesis' }
  const next: ContentBlock = { type: 'tool_use', id: 'next-long', name: 'read_file', input: {}, status: 'running' }
  const empty: ContentBlock = { type: 'text', text: '', phase: 'commentary', blokId: 'empty-synthesis' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `long-synthesis-${presentation}` }
  pacing.shown = [tool, synthesis]
  const { container, rerender } = render(<MessageRow {...props} blocks={[tool, synthesis]} />)
  const node = container.querySelector('.rv-mellem')!
  expect(node).toHaveTextContent(synthesis.text.slice(0, 350).trim())
  pacing.shown = [tool, synthesis, next, empty]
  rerender(<MessageRow {...props} blocks={[tool, synthesis, next, empty]} />)
  expect(container.querySelector('.rv-mellem')).toBe(node)
  expect(node).toHaveTextContent(synthesis.text.slice(0, 350).trim())
})

it.each(['chat', 'code'] as const)('tegner en syntese kun én gang når arbejdet foldes i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'one-synthesis-tool', name: 'read_file', input: {}, status: 'done' }
  const synthesis: ContentBlock = { type: 'text', text: 'Den unikke syntese', phase: 'commentary', blokId: 'one-synthesis' }
  const answer: ContentBlock = { type: 'text', text: 'Svar', phase: 'final_answer', code_answer_start: true, blokId: 'one-answer' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, runId: `one-synthesis-${presentation}` }
  pacing.shown = [tool, synthesis]
  const { container, rerender } = render(<MessageRow {...props} blocks={pacing.shown} />)
  const node = container.querySelector('.chat-flow-work-details .rv-mellem')
  pacing.shown = [tool, synthesis, answer]
  rerender(<MessageRow {...props} blocks={pacing.shown} />)
  expect(container.textContent?.match(/Den unikke syntese/g)).toHaveLength(1)
  expect(container.querySelector('.chat-flow-work-details .rv-mellem')).toBe(node)
})

it.each(['chat', 'code'] as const)('bevarer markdown og afsnit i arbejdsrundens syntese i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'markdown-tool', name: 'read_file', input: {}, status: 'done' }
  const synthesis: ContentBlock = { type: 'text', text: '**Vigtigt:** kontrolleret.\n\n- første\n- anden', phase: 'commentary', blokId: 'markdown-synthesis' }
  pacing.shown = [tool, synthesis]
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming status="working" blocks={pacing.shown} runId={`markdown-synthesis-${presentation}`} />)
  const block = container.querySelector('.rv-mellem')!
  expect(block.querySelector('strong')).toHaveTextContent('Vigtigt:')
  expect([...block.querySelectorAll('li')].map(item => item.textContent)).toEqual(['første', 'anden'])
})

it.each([
  ['chat', false], ['chat', true], ['code', false], ['code', true],
] as const)('overdrager arbejdsrunden ved syntesens første synlige tegn i %s (sent arbejde: %s)', (presentation, late) => {
  const tool: ContentBlock = { type: 'tool_use', id: 'tool', name: 'read_file', input: {}, status: 'done', roundComplete: true, roundKey: 'run:round:1' }
  const synthesis: ContentBlock = { type: 'text', text: 'Syntese', phase: 'commentary', blokId: 'synthesis' }
  const answer: ContentBlock = { type: 'text', text: 'Svar A', phase: 'final_answer', code_answer_start: true, blokId: 'answer' }
  const prefix = late ? [answer] : []
  const blocks = [...prefix, tool, synthesis]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, blocks, runId: `frontier-${presentation}` }
  pacing.shown = [...prefix, tool, { ...synthesis, text: '' }]
  const { container, rerender } = render(<MessageRow {...props} />)
  const round = container.querySelector('[data-round-state="active"]')
  expect(round).not.toBeNull()
  expect(container.querySelectorAll('[data-round-state="active"]')).toHaveLength(1)
  if (late) expect(container.querySelector('.chat-flow-answer')?.contains(round)).toBe(true)
  pacing.shown = [...prefix, tool, { ...synthesis, text: 'S' }]
  rerender(<MessageRow {...props} blocks={[...blocks]} />)
  expect(container.contains(round)).toBe(true)
  expect(container.querySelectorAll('[data-round-state="active"]')).toHaveLength(0)
  expect(container).toHaveTextContent('S')
  const next: ContentBlock = { type: 'tool_use', id: 'next', name: 'read_file', input: {}, status: 'running', roundKey: 'run:round:2' }
  pacing.shown = [...blocks, next]
  rerender(<MessageRow {...props} blocks={[...blocks, next]} />)
  expect(container.contains(round)).toBe(true)
  expect(round).not.toHaveAttribute('data-round-state', 'active')
  expect(container.querySelectorAll('[data-round-state="active"]')).toHaveLength(1)
})

it.each(['chat', 'code'] as const)('holder arbejdet fremme uden turhoved når turen afbrydes før et svar i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'interrupted-tool', name: 'read_file', input: { path: 'report.txt' }, status: 'done' }
  pacing.shown = [tool]
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming={false} status="interrupted" blocks={[tool]} runId={`interrupted-${presentation}`} />)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  const head = container.querySelector('.rv-tur')
  if (head) expect(head).not.toBeVisible()
  expect(container.querySelector('[data-code-round]')).toBeVisible()
})

it.each(['chat', 'code'] as const)('folder først når et erklæret svar er synligt og genåbner ikke ved sent arbejde i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'early', name: 'read_file', input: {}, status: 'done' }
  const answer: ContentBlock = { type: 'text', text: 'Svar A', phase: 'final_answer', code_answer_start: true, blokId: 'answer' }
  const late: ContentBlock = { type: 'tool_use', id: 'late', name: 'read_file', input: {}, status: 'running' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: true, status: 'working' as const, finalAnswerStarted: true, runId: `fold-boundary-${presentation}` }
  pacing.shown = [tool, { ...answer, text: '' }]
  const { container, rerender } = render(<MessageRow {...props} blocks={[tool, answer]} />)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  expect(container.querySelector('.rv-tur')).not.toBeVisible()
  pacing.shown = [tool, { ...answer, text: 'S' }]
  rerender(<MessageRow {...props} blocks={[tool, answer]} />)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  expect(container.querySelector('.rv-tur')).toBeVisible()
  pacing.shown = [tool, answer, late]
  rerender(<MessageRow {...props} blocks={[tool, answer, late]} />)
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('Svar A')
  expect(container.querySelector('.chat-flow-runde[data-plassering="efter"]')).not.toBeNull()
})

it.each(['chat', 'code'] as const)('holder en sen runde aktiv efter transportstop indtil pacen viser dens syntese i %s', presentation => {
  const answer: ContentBlock = { type: 'text', text: 'Svar A', phase: 'final_answer', code_answer_start: true, blokId: 'answer' }
  const late: ContentBlock = { type: 'tool_use', id: 'late', name: 'read_file', input: {}, status: 'done', roundComplete: true, roundKey: 'run:round:late' }
  const synthesis: ContentBlock = { type: 'text', text: 'Sent resultat', phase: 'commentary', blokId: 'late-synthesis' }
  const blocks = [answer, late, synthesis]
  pacing.shown = [answer, late, { ...synthesis, text: '' }]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    streaming: false, status: 'done' as const, blocks, runId: `tail-${presentation}`, paceFinalAnswer: true }
  const { container, rerender } = render(<MessageRow {...props} />)
  const round = container.querySelector('[data-round-state="active"]')
  expect(round).not.toBeNull()
  pacing.shown = [answer, late, { ...synthesis, text: 'S' }]
  rerender(<MessageRow {...props} blocks={[...blocks]} />)
  expect(container.contains(round)).toBe(true)
  expect(round).not.toHaveAttribute('data-round-state', 'active')
})

it.each(['chat', 'code'] as const)('lader en åben tænkning beholde sin aktive runde i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'tool', name: 'read_file', input: {}, status: 'done', roundComplete: true, roundKey: 'run:round:1' }
  const thought: ContentBlock = { type: 'thinking', thinking: 'Kontrollerer', blokId: 'thought', startet: 1, roundKey: 'run:round:1' }
  const blocks = [tool, thought]
  pacing.shown = blocks
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact"
    streaming status="working" blocks={blocks} runId={`open-thought-${presentation}`} />)
  expect(container.querySelectorAll('[data-round-state="active"]')).toHaveLength(1)
  expect(container.querySelector('[data-code-round]')).toHaveAttribute('data-round-state', 'active')
})

it.each(['chat', 'code'] as const)('bevarer det første svar når en senere terminal levering gemmes i %s', presentation => {
  const tool: ContentBlock = { type: 'tool_use', id: 'early', name: 'read_file', input: {}, status: 'done', roundKey: 'run:round:0' }
  const answer: ContentBlock = { type: 'text', text: 'Svar A', phase: 'final_answer', code_answer_start: true, blokId: 'answer', roundKey: 'run:round:1' }
  const late: ContentBlock = { type: 'tool_use', id: 'late', name: 'read_file', input: {}, status: 'done', roundKey: 'run:round:2' }
  const synthesis: ContentBlock = { type: 'text', text: 'Sen syntese', phase: 'commentary', blokId: 'late-text', roundKey: 'run:round:2' }
  const terminal: ContentBlock = { type: 'text', text: 'Afslutning', phase: 'final_answer', delivery: 'terminal', blokId: 'terminal', roundKey: 'run:round:3' }
  const blocks = [tool, answer, late, synthesis, terminal]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const, runId: `saved-${presentation}` }
  pacing.shown = blocks
  const { container, rerender } = render(<MessageRow {...props} blocks={blocks} streaming status="working" />)
  const answerNode = [...container.querySelectorAll('.chat-flow-answer p')].find(p => p.textContent === 'Svar A')!
  expect(answerNode).toBeVisible()
  rerender(<MessageRow {...props} blocks={blocks.map(b => ({ ...b }))} streaming={false} status="done" />)
  expect(answerNode).toBeVisible()
  expect([...container.querySelectorAll('.chat-flow-answer p')].find(p => p.textContent === 'Svar A')).toBe(answerNode)
})

it.each(['chat', 'code'] as const)('bevarer svarnoden efter streaminghalens afslutning i %s', presentation => {
  vi.useFakeTimers()
  try {
    const answer: ContentBlock = { type: 'text', text: 'Svar A', phase: 'final_answer', code_answer_start: true, blokId: 'answer' }
    pacing.shown = [answer]
    const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
      blocks: [answer], runId: `tail-node-${presentation}` }
    const { container, rerender } = render(<MessageRow {...props} streaming status="working" />)
    const node = [...container.querySelectorAll('.chat-flow-answer p')].find(p => p.textContent === 'Svar A')!
    expect(node).toBeVisible()
    rerender(<MessageRow {...props} streaming={false} status="done" />)
    act(() => vi.advanceTimersByTime(1000))
    expect([...container.querySelectorAll('.chat-flow-answer p')].find(p => p.textContent === 'Svar A')).toBe(node)
  } finally {
    vi.useRealTimers()
  }
})
