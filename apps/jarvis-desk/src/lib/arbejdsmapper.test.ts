import { afterEach, describe, expect, it } from 'vitest'
import { glemArbejdsmappe, husArbejdsmappe, laesArbejdsmapper, mappeNavn } from './arbejdsmapper'

describe('arbejdsmapper', () => {
  afterEach(() => localStorage.clear())
  it('stores trimmed unique paths newest first and caps history', () => {
    for (let i = 0; i < 10; i++) husArbejdsmappe(`/p/${i}`)
    expect(laesArbejdsmapper()).toHaveLength(8)
    expect(husArbejdsmappe(' /p/5 ')[0]).toBe('/p/5')
    expect(husArbejdsmappe('/p/5').filter((x) => x === '/p/5')).toHaveLength(1)
  })
  it('handles malformed storage, removal, and both path separators', () => {
    localStorage.setItem('jarvis-desk:code-ws-historik', '{'); expect(laesArbejdsmapper()).toEqual([])
    husArbejdsmappe('/a'); expect(glemArbejdsmappe('/a')).toEqual([])
    expect(mappeNavn('/a/b/')).toBe('b'); expect(mappeNavn('C:\\a\\b\\')).toBe('b')
  })
})
