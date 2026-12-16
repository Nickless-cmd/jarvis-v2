import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fladeLogNoegle, logFlade, nulstilFladeLog, opretFladeLogSender, saetFladeLogSender } from './fladeLog'

const obs = (blok = 'x', udfald = 'parse-null') => ({ udfald, foer: 'a', efter: 'b', blok, className: 'language-x', lang: 'x', kode: 'k' } as any)

describe('fladeLog', () => {
  beforeEach(nulstilFladeLog)
  it('deduplicates on outcome/language/first 40 characters', () => {
    const send = vi.fn(); saetFladeLogSender(send); const prefix = 'a'.repeat(40)
    logFlade(obs(prefix + 'one')); logFlade(obs(prefix + 'two')); expect(send).toHaveBeenCalledOnce()
    expect(fladeLogNoegle(obs(prefix + 'tail'))).toBe(`parse-null|x|${prefix}`)
  })
  it('is fail-open when sender throws', () => {
    saetFladeLogSender(() => { throw new Error('x') }); expect(() => logFlade(obs())).not.toThrow()
  })
  it('enriches with the current run id and strips raw content', () => {
    let run = 'r1'; const send = vi.fn(); const sender = opretFladeLogSender(() => run, send)
    sender(obs('secret')); run = 'r2'; sender(obs('secret2'))
    expect(send.mock.calls.map((c) => c[0].run_id)).toEqual(['r1', 'r2']); expect(send.mock.calls[0]![0].blok).toBe('')
  })
})
