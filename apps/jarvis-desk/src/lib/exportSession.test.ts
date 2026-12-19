import { afterEach, describe, expect, it, vi } from 'vitest'
import { getSession } from './api'
import { exportSessionMarkdown } from './exportSession'

vi.mock('./api', () => ({ getSession: vi.fn() }))

describe('exportSessionMarkdown', () => {
  afterEach(() => { delete (window as any).jarvisDesk })
  it('exports only user/assistant text via the native bridge with a sanitized name', async () => {
    vi.mocked(getSession).mockResolvedValue({ messages: [
      { role: 'user', content: [{ type: 'text', text: 'Hej' }] },
      { role: 'system', content: [{ type: 'text', text: 'secret' }] },
      { role: 'assistant', content: [{ type: 'thinking', thinking: 'hidden' }, { type: 'text', text: 'Svar' }] },
    ] } as any)
    const exportMarkdown = vi.fn().mockResolvedValue(true); (window as any).jarvisDesk = { exportMarkdown }
    await exportSessionMarkdown({} as any, 's', 'Min: chat!')
    expect(exportMarkdown).toHaveBeenCalledWith('# Min: chat!\n\n## Bjørn\nHej\n\n## Jarvis\nSvar\n', 'Min_chat.md')
  })
})
