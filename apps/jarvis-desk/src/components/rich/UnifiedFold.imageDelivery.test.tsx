import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'
import { SettingsProvider } from '../../contexts/SettingsContext'
import type { PropsWithChildren } from 'react'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

const work: ContentBlock = { type: 'tool_use', id: 'tool-images', name: 'call_loaded_tool', input: {}, status: 'done' }
const image = (id: string): ContentBlock => ({ type: 'image', src: 'data:image/png;base64,AAAA', alt: id,
  attachment_id: id, tool_use_id: 'tool-images', kilde: 'generated', delivery: 'published' }) as ContentBlock
const answer: ContentBlock = { type: 'text', text: 'Her er besvarelsen.', phase: 'final_answer', code_answer_start: true, blokId: 'answer-id' }
const wrapper = ({ children }: PropsWithChildren) => <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 't' }}>{children}</SettingsProvider>

it.each(['chat', 'code'] as const)('bevarer publicerede billeders node og plads gennem svar og gemt visning i %s', presentation => {
  const blocks = [work, image('first-image'), image('second-image')]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const, runId: `image-run-${presentation}`, turId: `image-turn-${presentation}` }
  const { container, rerender } = render(<MessageRow {...props} blocks={blocks.slice(0, 2)} streaming status="working" finalAnswerStarted={false} />, { wrapper })
  expect(screen.queryByAltText('first-image')).not.toBeInTheDocument()
  rerender(<MessageRow {...props} blocks={blocks} streaming status="working" finalAnswerStarted={false} />)
  expect(screen.queryByAltText('first-image')).not.toBeInTheDocument()
  expect(screen.queryByAltText('second-image')).not.toBeInTheDocument()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  const markedAnswer = { ...answer, text: `⟦flade:first-image⟧⟦flade:second-image⟧${answer.text}` }
  rerender(<MessageRow {...props} blocks={[...blocks, markedAnswer]} streaming status="working" finalAnswerStarted />)
  const first = screen.getAllByAltText('first-image')[0]!
  const second = screen.getAllByAltText('second-image')[0]!
  expect(first).toBeVisible()
  expect(second).toBeVisible()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  const text = container.querySelector('.chat-flow-answer p')!
  expect(text).toHaveTextContent('Her er besvarelsen.')
  expect(screen.getAllByAltText('first-image')[0]!).toBe(first)
  expect(screen.getAllByAltText('second-image')[0]!).toBe(second)
  expect(first.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const saved = blocks.map(block => block.type === 'image' ? { ...block, src: undefined, delivery: 'terminal' as const } : block)
  rerender(<MessageRow {...props} blocks={[saved[0]!, { ...answer, text: '' }, ...saved.slice(1), answer]} streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getAllByAltText('first-image')[0]!).toBe(first)
  expect(screen.getAllByAltText('second-image')[0]!).toBe(second)
  expect(first.compareDocumentPosition(container.querySelector('.chat-flow-answer p')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it.each(['chat', 'code'] as const)('viser en menneskelig status for et værktøjskald i %s', presentation => {
  const active = { ...work, status: 'running' as const }
  const { container } = render(<MessageRow role="assistant" presentation={presentation} density="compact" streaming
    status="working" blocks={[active]} workingStep="Call loaded tool" runId={`label-${presentation}`} />)
  const round = container.querySelector('[data-round-state="active"]')!
  expect(round).toBeVisible()
  expect(round).not.toHaveTextContent(/call.loaded.tool/i)
})

it.each(['chat', 'code'] as const)('bevarer en publiceret flade når en tidligere, gentaget reference gemmes i %s', presentation => {
  const pub = (name: string, tool: string): ContentBlock => ({ type: 'image', filename: name,
    alt: name, src: 'data:image/png;base64,AAAA', url: `http://t/${name}`,
    delivery: 'published', kilde: 'published', tool_use_id: tool })
  const tool = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'publish_file', input: {}, status: 'done' })
  const note = (id: string): ContentBlock => ({ type: 'text', text: `Arbejde ${id}`, phase: 'commentary',
    code_answer_protocol: 1, blokId: id })
  const first = pub('første.png', 'one')
  const duplicate = pub('første.png', 'duplicate')
  const second = pub('anden.png', 'two')
  // Both distinct tool calls now produce a live event as well as a saved
  // reference, so the first publication keeps its own chronological slot.
  const live = [tool('one'), first, note('a'), tool('duplicate'), duplicate, note('b'), tool('two'), second,
    note('c'), { ...answer, code_answer_protocol: 1 }]
  const saved = [tool('one'), first, note('a'), tool('duplicate'), duplicate, note('b'), tool('two'), second,
    note('c'), { ...answer, code_answer_protocol: 1 }]
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    runId: `duplicate-surface-${presentation}`, turId: `duplicate-surface-${presentation}` }
  const { rerender } = render(<MessageRow {...props} blocks={live} streaming status="working" finalAnswerStarted />, { wrapper })
  expect(screen.queryByAltText('første.png')).not.toBeInTheDocument()
  expect(screen.queryByAltText('anden.png')).not.toBeInTheDocument()
  const errors = vi.spyOn(console, 'error')
  try {
    rerender(<MessageRow {...props} blocks={saved} streaming={false} status="done" finalAnswerStarted />)
    const copies = screen.getAllByAltText('første.png')
    expect(copies).toHaveLength(2)
    const other = screen.getByAltText('anden.png')
    rerender(<MessageRow {...props} blocks={saved.slice(3)} streaming={false} status="done" finalAnswerStarted />)
    expect(screen.getByAltText('første.png')).toBe(copies[1])
    expect(screen.getByAltText('anden.png')).toBe(other)
    expect(errors.mock.calls.filter(([msg]) => String(msg).includes('same key'))).toEqual([])
  } finally {
    errors.mockRestore()
  }
})

it.each(['chat', 'code'] as const)('holder en video tilbage til foldning og bevarer noden ved gemt reference i %s', presentation => {
  const video: ContentBlock = { type: 'video', src: 'data:video/mp4;base64,AAAA', filename: 'film.mp4',
    attachment_id: 'film-id', tool_use_id: 'tool-images', kilde: 'generated', delivery: 'published' }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    runId: `video-run-${presentation}`, turId: `video-turn-${presentation}` }
  const { container, rerender } = render(<MessageRow {...props} blocks={[work, video]} streaming status="working" finalAnswerStarted={false} />, { wrapper })
  expect(container.querySelector('video')).toBeNull()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  const markedAnswer = { ...answer, text: `⟦flade:film-id⟧${answer.text}` }
  rerender(<MessageRow {...props} blocks={[work, video, markedAnswer]} streaming status="working" finalAnswerStarted />)
  const player = container.querySelector('video')!
  expect(player).toBeVisible()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  const text = container.querySelector('.chat-flow-answer p')!
  expect(player.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  rerender(<MessageRow {...props} blocks={[work, { ...answer, text: '' }, { ...video, src: undefined, delivery: 'terminal' }, answer]} streaming={false} status="done" finalAnswerStarted />)
  expect(container.querySelector('video')).toBe(player)
  expect(player.compareDocumentPosition(container.querySelector('.chat-flow-answer p')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it.each(['chat', 'code'] as const)('viser en publiceret flade uden markør når svaret er afsluttet i %s', presentation => {
  const picture = image(`unplaced-${presentation}`)
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    runId: `unplaced-run-${presentation}`, turId: `unplaced-turn-${presentation}` }
  const blocks = [work, picture, answer]
  const { rerender } = render(<MessageRow {...props} blocks={blocks} streaming status="working" finalAnswerStarted />, { wrapper })
  expect(screen.queryByAltText(`unplaced-${presentation}`)).not.toBeInTheDocument()
  rerender(<MessageRow {...props} blocks={blocks} streaming={false} status="done" finalAnswerStarted />)
  expect(screen.getByAltText(`unplaced-${presentation}`)).toBeVisible()
})

it.each([
  ['chat', 'image'], ['chat', 'video'], ['code', 'image'], ['code', 'video'],
] as const)('bevarer %s/%s på samme plads når en forfattermarkør persisteres', (presentation, kind) => {
  const id = `marker-${kind}-${presentation}`
  const surface: ContentBlock = kind === 'image' ? image(id) : {
    type: 'video', src: 'data:video/mp4;base64,AAAA', filename: 'film.mp4',
    attachment_id: id, tool_use_id: 'tool-images', kilde: 'generated', delivery: 'published',
  }
  const liveAnswer: ContentBlock = { ...answer, text: `Før ⟦flade:${id}⟧ efter` }
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    runId: `marker-run-${kind}-${presentation}`, turId: `marker-turn-${kind}-${presentation}` }
  const { container, rerender } = render(<MessageRow {...props} blocks={[work, surface, liveAnswer]}
    streaming status="working" finalAnswerStarted />, { wrapper })
  const selector = kind === 'image' ? `img[alt="${id}"]` : 'video'
  const liveNode = container.querySelector(selector)!
  expect(liveNode).toBeVisible()
  const liveBeforeText = !!(liveNode.compareDocumentPosition(container.querySelector('.chat-flow-answer p')!) & Node.DOCUMENT_POSITION_FOLLOWING)

  // Persistens splitter teksten ved forfatterens eksisterende placeringsmarkør.
  const saved = [work, { ...answer, text: 'Før ' }, { ...surface, delivery: 'terminal' }, { ...answer, text: ' efter', blokId: 'answer-after' }] as ContentBlock[]
  rerender(<MessageRow {...props} blocks={saved} streaming={false} status="done" finalAnswerStarted />)
  const savedNode = container.querySelector(selector)!
  expect(savedNode).toBe(liveNode)
  const savedBeforeText = !!(savedNode.compareDocumentPosition(container.querySelector('.chat-flow-answer p')!) & Node.DOCUMENT_POSITION_FOLLOWING)
  expect(savedBeforeText).toBe(liveBeforeText)
})

it.each(['chat', 'code'] as const)('bevarer allerede synlig tekst når en markør senere leverer en flade i %s', presentation => {
  const id = `later-${presentation}`
  const picture = image(id)
  const props = { role: 'assistant' as const, presentation, density: 'compact' as const,
    runId: `later-run-${presentation}`, turId: `later-turn-${presentation}` }
  const firstText = { ...answer, text: 'Før ' }
  const { container, rerender } = render(<MessageRow {...props} blocks={[work, picture, firstText]} streaming
    status="working" finalAnswerStarted />, { wrapper })
  const paragraph = container.querySelector('.chat-flow-answer p')!
  expect(paragraph).toHaveTextContent('Før')
  expect(screen.queryByAltText(id)).not.toBeInTheDocument()
  const marked = { ...answer, text: `Før ⟦flade:${id}⟧ efter` }
  rerender(<MessageRow {...props} blocks={[work, picture, marked]} streaming status="working" finalAnswerStarted />)
  expect(container.querySelector('.chat-flow-answer p')).toBe(paragraph)
  const node = screen.getByAltText(id)
  expect(paragraph.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const saved = [work, firstText, { ...picture, delivery: 'terminal' as const }, { ...answer, text: ' efter', blokId: 'after' }]
  rerender(<MessageRow {...props} blocks={saved} streaming={false} status="done" finalAnswerStarted />)
  expect(container.querySelector('.chat-flow-answer p')).toBe(paragraph)
  expect(screen.getByAltText(id)).toBe(node)
})
