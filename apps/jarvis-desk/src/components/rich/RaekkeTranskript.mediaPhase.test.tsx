import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { RaekkeTranskript } from './RaekkeTranskript'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: {} }) }))

const work: ContentBlock = { type: 'tool_use', id: 'media-phase-work', name: 'read_file', input: {}, status: 'done' }
const media: ContentBlock = { type: 'file', filename: 'report.txt', mime_type: 'text/plain', attachment_id: 'media-phase-file' }

describe('legacy media does not declare the answer phase', () => {
  it.each<ContentBlock>([media,
    { type: 'image', src: 'data:image/png;base64,AA==', alt: 'phase image' },
    { type: 'video', src: '/phase-test.mp4' },
  ])('keeps ongoing work open for $type until the runtime declares an answer', (media) => {
    const view = render(<RaekkeTranskript blocks={[work, media]} streaming finalAnswerStarted={false} />)
    expect(view.container.querySelector('.rv-gruppe-ydre')).toHaveAttribute('data-aaben', 'true')
    view.rerender(<RaekkeTranskript blocks={[work, media]} streaming finalAnswerStarted />)
    expect(view.container.querySelector('.rv-gruppe-ydre')).toHaveAttribute('data-aaben', 'false')
  })
  it('keeps completed legacy attachments available', () => {
    const view = render(<RaekkeTranskript blocks={[work, media]} streaming={false} />)
    expect(view.container.querySelector('.rv-svar')?.textContent).toContain('report.txt')
  })
})
