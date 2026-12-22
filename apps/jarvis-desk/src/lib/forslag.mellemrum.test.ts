import { describe, it, expect } from 'vitest'
import { erAcceptMellemrum } from './forslag'

describe('erAcceptMellemrum', () => {
  it.each([
    ['', ' ', true],
    ['', '  ', true],
    ['', '\n', true],
    ['', '', false],
    ['', 'a', false],
    ['', ' a', false],
    ['hej', 'hej ', false],
    [' ', '  ', false],
  ])('foer=%j efter=%j → %s', (foer, efter, ventet) => {
    expect(erAcceptMellemrum(foer, efter)).toBe(ventet)
  })
})
