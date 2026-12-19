import { describe, expect, it } from 'vitest'
import { initialStreamState, streamReducer, liveBlokke, type StreamState } from './streamReducer'
import type { StreamEvent } from './sseProtocol'
import { erKendtKatalogVersion, UI_CATALOG_VERSION } from './uiKatalog'

const spil = (events: StreamEvent[], s: StreamState = initialStreamState()) => events.reduce(streamReducer, s)
const start: StreamEvent[] = [
  { type: 'message_start', message: { id: 'run-1', model: 'm', provider: 'p', lane: 'l', usage: { input_tokens: 1, output_tokens: 0 } } } as unknown as StreamEvent,
  { type: 'system_event', kind: 'run', payload: { run_id: 'run-1' } } as unknown as StreamEvent,
  { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', phase: 'final_answer' } } as unknown as StreamEvent,
  { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Hej verden, tal 42.' } } as unknown as StreamEvent,
]
const rettelse = (surface: string, revision: number, start: number, end: number, previous: string, corrected: string) =>
  ({ type: 'system_event', kind: 'scan_correction', payload: { run_id: 'run-1', surface_id: surface, revision, block_id: 'b0', start, end, previous, corrected } }) as unknown as StreamEvent
const tekst = (s: StreamState) => { const b = liveBlokke(s).find((x) => x.type === 'text'); return b && b.type === 'text' ? b.text : '' }

describe('ukendt kortversion (90)', () => {
  const kort = (extra: Record<string, unknown>) => ({ type: 'system_event', kind: 'registered_tool_card', payload: {
    run_id: 'run-1', index: 1, id: 'card-' + 'a'.repeat(32), name: 'routine_change', label: 'Rutine', result: 'Rutinen er omdøbt.', ...extra } }) as unknown as StreamEvent

  it('kendt/fraværende version giver kort; ukendt giver ren tekst', () => {
    expect(UI_CATALOG_VERSION).toBe(1)
    expect([undefined, null, 1].map(erKendtKatalogVersion)).toEqual([true, true, true])
    expect([2, '1', 0, 1.5, NaN].map(erKendtKatalogVersion)).toEqual([false, false, false, false, false])
    const kendt = spil([kort({ catalog_version: 1 })], spil(start))
    expect(kendt.blocks[1]?.type).toBe('tool_use')
    const ukendt = spil([kort({ catalog_version: 7 })], spil(start))
    const b = ukendt.blocks[1]
    expect(b?.type).toBe('text')
    expect(b && b.type === 'text' ? b.text : '').toBe('Rutinen er omdøbt.')
    expect(JSON.stringify(ukendt.blocks[1])).not.toContain('card-')
  })
})

describe('snapshot-resync efter tabt patch (44)', () => {
  it('sammenhængende revisioner anvendes uden resync', () => {
    const s = spil([rettelse('s1', 1, 0, 3, 'Hej', 'Hello')], spil(start))
    expect(tekst(s)).toContain('Hello verden')
    expect(s.snapshotResync ?? null).toBeNull()
    expect(s.fladeRevisioner).toEqual({ s1: 1 })
  })
  it('hul i revisioner: patchen anvendes ikke og resync markeres', () => {
    const s = spil([rettelse('s1', 3, 0, 3, 'Hej', 'Hello')], spil(start))
    expect(tekst(s)).toBe('Hej verden, tal 42.')
    expect(s.snapshotResync).toEqual({ surfaceId: 's1', forventet: 1, modtaget: 3 })
  })
  it('hul efter en anvendt revision detekteres også, og genspil rammer ikke hullet', () => {
    const a = spil([rettelse('s1', 1, 0, 3, 'Hej', 'Hello')], spil(start))
    expect(spil([rettelse('s1', 1, 0, 3, 'Hej', 'Hello')], a).snapshotResync ?? null).toBeNull()
    const hul = spil([rettelse('s1', 3, 6, 12, 'verden', 'world')], a)
    expect(hul.snapshotResync).toEqual({ surfaceId: 's1', forventet: 2, modtaget: 3 })
    expect(tekst(hul)).not.toContain('world')
  })
  it('nyt run nulstiller revisioner og resync', () => {
    const hul = spil([rettelse('s1', 3, 0, 3, 'Hej', 'Hello')], spil(start))
    const nyt = spil([{ type: 'message_start', message: { id: 'run-2', model: 'm', provider: 'p', lane: 'l', usage: { input_tokens: 1, output_tokens: 0 } } } as unknown as StreamEvent], hul)
    expect(nyt.snapshotResync).toBeUndefined()
    expect(nyt.fladeRevisioner).toBeUndefined()
  })
})

describe('snapshot-resync ved relay_gap og projection_omitted (44)', () => {
  const signal = (kind: string, payload: Record<string, unknown> = {}) =>
    ({ type: 'system_event', kind, payload }) as unknown as StreamEvent
  it.each(['relay_gap', 'projection_omitted'] as const)('%s udløser resync, gentagelse tæller op', (kind) => {
    const a = spil([signal(kind, { resume_idx: 5 })], spil(start))
    expect(a.snapshotResync).toEqual({ kilde: kind, taeller: 1 })
    expect(spil([signal(kind)], a).snapshotResync).toEqual({ kilde: kind, taeller: 2 })
    expect(tekst(a)).toBe('Hej verden, tal 42.')
  })
  it('nyt run nulstiller signal-resync', () => {
    const a = spil([signal('relay_gap')], spil(start))
    const nyt = spil([{ type: 'message_start', message: { id: 'run-2', model: 'm', provider: 'p', lane: 'l', usage: { input_tokens: 1, output_tokens: 0 } } } as unknown as StreamEvent], a)
    expect(nyt.snapshotResync).toBeUndefined()
  })
})
