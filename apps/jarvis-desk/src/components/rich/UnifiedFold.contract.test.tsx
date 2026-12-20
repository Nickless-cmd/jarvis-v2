import { fireEvent, render as rtlRender, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'
import { SettingsProvider } from '../../contexts/SettingsContext'
import type { ReactElement, PropsWithChildren } from 'react'
const wrapper = ({ children }: PropsWithChildren) => <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 't' }}>{children}</SettingsProvider>
const render = (ui: ReactElement) => rtlRender(ui, { wrapper })

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))
const tool = (id: string, roundKey?: string): ContentBlock => ({ type: 'tool_use', id, roundKey, name: 'read_file', input: { path: `${id}.txt` }, status: 'done' })
const text = (id: string, value: string, extra = {}): ContentBlock => ({ type: 'text', text: value, blokId: id, ...extra })

it.each(['chat', 'code'] as const)('holder første viste svar udenfor efter senere metadata og remount i %s', presentation => {
  const props = { role: 'assistant' as const, density: 'compact' as const, presentation,
    turId: `fixed-boundary-${presentation}`, runId: `fixed-boundary-${presentation}` }
  const early = [tool('early'), text('opening', 'Jeg undersøger sagen.', { phase: 'commentary' })]
  const answer = text('answer', 'Det oprindelige svar.', { phase: 'final_answer' })
  const { container, rerender, unmount } = render(<MessageRow {...props} blocks={early} streaming status="working" />)
  const fold = () => container.querySelector('.chat-flow-gruppe-ydre')
  expect(fold()).toHaveAttribute('data-aaben', 'true')
  rerender(<MessageRow {...props} blocks={[...early, answer]} streaming status="working" finalAnswerStarted />)
  expect(fold()).toHaveAttribute('data-aaben', 'false')
  const paragraph = container.querySelector('.chat-flow-answer p')!
  expect(paragraph).toHaveTextContent('Det oprindelige svar.')
  expect(paragraph.closest('.chat-flow-answer')).not.toBeNull()
  // Newer round metadata must not turn a previously presented legacy answer back into work.
  const late = [...early, answer, tool('late', 'run:round:3'),
    text('late-synthesis', 'En vigtig tilføjelse.', { roundKey: 'run:round:3', code_answer_protocol: 1, phase: 'commentary' })]
  rerender(<MessageRow {...props} blocks={late} streaming status="working" finalAnswerStarted />)
  expect(fold()).toHaveAttribute('data-aaben', 'false')
  expect(container.querySelector('.chat-flow-answer p')).toBe(paragraph)
  expect(paragraph.closest('.chat-flow-answer')).not.toBeNull()
  expect(container.querySelector('.chat-flow-answer')).toHaveTextContent('En vigtig tilføjelse.')
  rerender(<MessageRow {...props} blocks={late} streaming={false} status="done" finalAnswerStarted />)
  expect(container.querySelector('.chat-flow-answer p')).toBe(paragraph)
  expect(container.querySelector('.chat-flow-runde[data-plassering="efter"]')).toHaveAttribute('data-levetid', 'kollapset')
  fireEvent.click(container.querySelector('button.rv-tur')!)
  expect(fold()).toHaveAttribute('data-aaben', 'true')
  expect(container.querySelector('.chat-flow-runde[data-plassering="efter"]')).toHaveAttribute('data-levetid', 'aaben')
  unmount()
  const remount = render(<MessageRow {...props} blocks={late} streaming={false} status="done" finalAnswerStarted />)
  expect(remount.container.querySelector('.chat-flow-answer')).toHaveTextContent('Det oprindelige svar.')
  expect(remount.container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
})

for (const presentation of ['chat', 'code'] as const) {
  for (const type of ['image', 'video'] as const) {
    it.each([undefined, 'published'] as const)(`${presentation}: ${type} uden attachment-id vises kun efter foldet (%s)`, delivery => {
      const media: ContentBlock = type === 'image'
        ? { type, src: 'data:image/png;base64,AAAA', url: 'https://example.test/preview.png', alt: 'Medieresultat', delivery }
        : { type, src: 'data:video/mp4;base64,AAAA', url: 'https://example.test/preview.mp4', filename: 'preview.mp4', delivery }
      const props = { role: 'assistant' as const, density: 'compact' as const, presentation, turId: `media-${presentation}-${type}-${delivery}` }
      const work = [tool('producer'), media, text('syn', 'Arbejdet fortsætter.', { code_answer_protocol: 1 })]
      const { container, rerender } = render(<MessageRow {...props} blocks={work} streaming status="working" />)
      expect(container.querySelector('img, video')).toBeNull()
      const complete = [...work, text('final', 'Her er resultatet.', { code_answer_start: true, code_answer_protocol: 1 })]
      rerender(<MessageRow {...props} blocks={complete} streaming={false} status="done" finalAnswerStarted />)
      expect(container.querySelector('.chat-flow-answer img, .chat-flow-answer video')).not.toBeNull()
      expect(container.querySelector('.chat-flow-gruppe-ydre img, .chat-flow-gruppe-ydre video')).toBeNull()
      fireEvent.click(container.querySelector('button.rv-tur')!)
      expect(container.querySelector('.chat-flow-gruppe-ydre img, .chat-flow-gruppe-ydre video')).toBeNull()
      expect(container.querySelectorAll('img, video')).toHaveLength(1)
    })
  }
}

it('en billedmarkør i en tidlig syntese må ikke vise billedet eller flytte foldgrænsen', () => {
  const media: ContentBlock = { type: 'image', attachment_id: 'pic', src: 'data:image/png;base64,AAAA', delivery: 'published', alt: 'Tidlig reference' }
  const blocks = [tool('early'), media, text('syn', 'Tjekker ⟦flade:pic⟧ videre.', { code_answer_protocol: 1 })]
  const props = { role: 'assistant' as const, density: 'compact' as const, presentation: 'chat' as const, turId: 'early-marker-contract' }
  const { container, rerender } = render(<MessageRow {...props} blocks={blocks} streaming status="working" />)
  expect(container.querySelector('img')).toBeNull()
  expect(container.querySelector('.chat-flow-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
  rerender(<MessageRow {...props} blocks={[...blocks, text('final', 'Resultat: ⟦flade:pic⟧', { code_answer_start: true, code_answer_protocol: 1 })]} streaming status="working" finalAnswerStarted />)
  expect(screen.getByAltText('Tidlig reference').closest('.chat-flow-answer')).not.toBeNull()
  expect(container.querySelector('.chat-flow-gruppe-ydre img')).toBeNull()
})
