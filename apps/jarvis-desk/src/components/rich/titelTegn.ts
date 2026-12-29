const segmenter = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter('da', { granularity: 'grapheme' }) : null
export function titelTegn(s: string) {
  return segmenter ? Array.from(segmenter.segment(s), part => part.segment) : Array.from(s)
}
