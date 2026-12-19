import { describe, it, expect } from 'vitest'
import { mapMarkdownParts } from './renderAckMapping'

describe('render evidence mapping', () => {
  it('maps unchanged split blocks across removed separator newlines in UTF-16', () => {
    expect(mapMarkdownParts('😀\n\nnext\n\nlast', ['😀\n', 'next\n', 'last'])).toEqual([0, 4, 10])
  })
  it('rejects altered, inserted, reordered and non-newline gaps', () => {
    expect(mapMarkdownParts('abc\n\ndef', ['abc\n', 'DEF'])).toBeNull()
    expect(mapMarkdownParts('abc def', ['abc', 'def'])).toBeNull()
    expect(mapMarkdownParts('abc\n\ndef', ['def', 'abc'])).toBeNull()
    expect(mapMarkdownParts('abc\n\ndef', ['abc\n', 'prefixdef'])).toBeNull()
  })
  it('rejects excessive input', () => {
    expect(mapMarkdownParts('x'.repeat(1_000_001), ['x'])).toBeNull()
    expect(mapMarkdownParts('x', Array(4097).fill('x'))).toBeNull()
  })
})
