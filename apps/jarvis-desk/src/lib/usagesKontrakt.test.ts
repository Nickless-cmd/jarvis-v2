import { describe, expect, it } from 'vitest'
import { erUsagesTool, parseUsages } from './usagesKontrakt'

const tool = (result: unknown, extra = {}) => ({ id: 'tool-1', name: 'find_usages', status: 'complete', input: { name: 'fallback' }, result, ...extra } as any)

describe('usagesKontrakt', () => {
  it('recognizes only navigation usage tools', () => {
    expect(erUsagesTool(tool('{}'))).toBe(true); expect(erUsagesTool({ name: 'bash' } as any)).toBe(false)
  })
  it('rejects running, invalid, error, and missing-hits results', () => {
    expect(parseUsages(tool('{}', { status: 'running' }))).toEqual({ ok: false, fejl: 'Opslaget kører stadig …' })
    expect(parseUsages(tool('nope')).ok).toBe(false)
    expect(parseUsages(tool(JSON.stringify({ status: 'error', error: 'bad' })))).toEqual({ ok: false, fejl: 'bad' })
    expect(parseUsages(tool('{}')).ok).toBe(false)
  })
  it('normalizes valid hits and filters malformed ones', () => {
    const r = parseUsages(tool(JSON.stringify({ hits: [{ file: 'a.ts', line: 4, kind: 'read' }, { line: 2 }], truncated: true, backend: 'lsp' })))
    expect(r).toEqual({ ok: true, svar: { tool: 'find_usages', toolId: 'tool-1', navn: 'fallback', backend: 'lsp', hits: [{ file: 'a.ts', line: 4, kind: 'read', snippet: undefined, enclosing: undefined }], truncated: true } })
  })
})
