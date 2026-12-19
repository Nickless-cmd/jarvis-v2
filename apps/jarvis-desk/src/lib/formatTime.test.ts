import { afterEach, describe, expect, it, vi } from 'vitest'
import { blocksToPlainText, formatRelativeTime } from './formatTime'

describe('formatRelativeTime', () => {
  afterEach(() => vi.useRealTimers())

  it('uses each relative-time boundary', () => {
    vi.useFakeTimers(); vi.setSystemTime(new Date('2026-01-02T12:00:00Z'))
    expect(formatRelativeTime('2026-01-02T11:59:31Z')).toBe('nu')
    expect(formatRelativeTime('2026-01-02T11:55:00Z')).toBe('5 min siden')
    expect(formatRelativeTime('2026-01-02T10:00:00Z')).toBe('2 t siden')
    expect(formatRelativeTime('2026-01-01T10:00:00Z')).not.toContain('siden')
  })
})

describe('blocksToPlainText', () => {
  it('keeps only non-empty text blocks in order', () => {
    expect(blocksToPlainText([
      { type: 'text', text: 'først' }, { type: 'thinking', thinking: 'hemmeligt' },
      { type: 'text' }, { type: 'text', text: 'sidst' },
    ])).toBe('først\n\nsidst')
  })
})
