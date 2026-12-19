import { describe, expect, it } from 'vitest'
import { pasteChipLabel } from './pasteLabels'

const p = (state: string, extra = {}) => ({ lineCount: 3, state, durable: true, exhausted: false, ...extra } as any)

describe('pasteChipLabel', () => {
  it.each([
    ['syncing', {}, 'Indsat tekst +3 linjer — uploader…'],
    ['failed', { error: 'for stor' }, 'Indsat tekst +3 linjer — for stor'],
    ['failed', {}, 'Indsat tekst +3 linjer — upload fejlede'],
    ['synced', {}, 'Indsat tekst +3 linjer — klar'],
    ['local', { durable: false }, 'Indsat tekst +3 linjer — kun i hukommelsen'],
    ['local', {}, 'Indsat tekst +3 linjer'],
  ])('labels %s truthfully', (state, extra, expected) => {
    expect(pasteChipLabel(p(state, extra))).toBe(expected)
  })
})
