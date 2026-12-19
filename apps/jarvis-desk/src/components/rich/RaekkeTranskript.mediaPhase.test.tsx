import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { RaekkeTranskript } from './RaekkeTranskript'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: {} }) }))

const work: ContentBlock = { type: 'tool_use', id: 'media-phase-work', name: 'read_file', input: {}, status: 'done' }
const media: ContentBlock = { type: 'file', filename: 'report.txt', mime_type: 'text/plain', attachment_id: 'media-phase-file' }

describe('a media surface is delivered by runtime metadata, never by arriving late', () => {
  it.each<ContentBlock>([media,
    { type: 'image', src: 'data:image/png;base64,AA==', alt: 'phase image' },
    { type: 'video', src: '/phase-test.mp4' },
  ])('keeps ongoing work open for unstamped $type; folds only once the runtime stamps the delivery', (media) => {
    const view = render(<RaekkeTranskript blocks={[work, media]} streaming />)
    expect(view.container.querySelector('.rv-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    // Transportflaget alene leverer intet: blokken bærer ikke runtimes stempel.
    view.rerender(<RaekkeTranskript blocks={[work, media]} streaming />)
    expect(view.container.querySelector('.rv-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    const stamped = { ...media, delivery: 'terminal' } as ContentBlock
    view.rerender(<RaekkeTranskript blocks={[work, stamped]} streaming />)
    expect(view.container.querySelector('.rv-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  })
  it('keeps a delivered attachment in the answer', () => {
    const view = render(<RaekkeTranskript blocks={[work, { ...media, delivery: 'terminal' } as ContentBlock]} streaming={false} />)
    expect(view.container.querySelector('.rv-svar')?.textContent).toContain('report.txt')
  })
  it('keeps an undelivered attachment as a work artifact, outside the answer', () => {
    const view = render(<RaekkeTranskript blocks={[work, media]} streaming={false} />)
    expect(view.container.querySelector('.rv-svar')?.textContent ?? '').not.toContain('report.txt')
  })
})
