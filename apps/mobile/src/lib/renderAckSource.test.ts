import { findFladeSpans, resolveSource } from './renderAckSource'

const fence = '```jarvis-ui\n{"type":"badge"}\n```'

describe('renderAckSource', () => {
  it('finder lukkede jarvis-ui-hegn med tegnpositioner, ikke åbne', () => {
    const md = `Hej\n\n${fence}\n\nSlut`
    const [s] = findFladeSpans(md)
    expect(md.slice(s!.start, s!.end)).toBe(fence)
    expect(findFladeSpans('```jarvis-ui\n{"a":')).toEqual([])
    expect(findFladeSpans('```js\nx\n```')).toEqual([])
  })

  it('oversætter til strømindeks og position i den rå blok (flere segmenter i én boble)', () => {
    const a = 'Første blok.\n\n'
    const b = `${fence}\n`
    const md = a + b
    const r = resolveSource({ turn: 't', segments: [{ index: 1, from: 0, len: a.length }, { index: 4, from: a.length, len: b.length }] },
      md, md, '{"type":"badge"}\n')
    expect(r).toEqual({ turn: 't', blockIndex: 4, start: 0, end: fence.length })
  })

  it('ingen adresse når teksten er ændret, koden er tvetydig, eller spannet krydser segmenter', () => {
    const src = { turn: 't', segments: [{ index: 0, from: 0, len: 10 }, { index: 1, from: 10, len: 100 }] }
    expect(resolveSource(src, fence, fence + ' ', '{"type":"badge"}')).toBeUndefined()
    const dup = `${fence}\n\n${fence}`
    expect(resolveSource({ turn: 't', segments: [{ index: 0, from: 0, len: dup.length }] }, dup, dup, '{"type":"badge"}')).toBeUndefined()
    expect(resolveSource(src, fence, fence, '{"type":"badge"}')).toBeUndefined()
  })
})
