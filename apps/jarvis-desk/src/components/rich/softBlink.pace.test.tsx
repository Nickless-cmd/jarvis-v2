import { act, render } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { initialStreamState, liveChatBlokke, streamReducer } from '../../lib/streamReducer'
import type { StreamEvent } from '../../lib/sseProtocol'
import { ChatFlowPresentation } from './ChatFlowPresentation'

const original = Element.prototype.animate
afterEach(() => {
  Element.prototype.animate = original
  vi.unstubAllGlobals()
})

const flade = '\n\n```jarvis-ui\n{"type":"stats","title":"Tal","items":[{"label":"A","value":"1"}]}\n```\n\n'
const svar = 'Før.' + flade + 'Mellem.' + flade + 'Sidste linje.'

async function replay(chunks: number[], enabled: boolean) {
  const frames = new Map<number, FrameRequestCallback>()
  let id = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => { frames.set(++id, cb); return id })
  vi.stubGlobal('cancelAnimationFrame', (n: number) => frames.delete(n))
  const animate = vi.fn(() => ({ cancel() {} }))
  Element.prototype.animate = enabled ? animate as unknown as typeof original : original
  const run = chunks.join('-') + '-' + enabled
  let state = streamReducer(initialStreamState(), {
    type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', phase: 'final_answer' },
  } as StreamEvent)
  const tree = (done = false) => <SettingsProvider><ChatFlowPresentation
    density="compact" streaming={!done} status={done ? 'done' : 'working'} runId={run}
    finalAnswerStarted paceFinalAnswer flushFinalAnswer={done} blocks={liveChatBlokke(state)}
  /></SettingsProvider>
  const view = render(tree())
  const timeline = []
  let offset = 0
  for (let tick = 0; tick < svar.length + 90; tick++) {
    if (offset < svar.length) {
      const text = svar.slice(offset, offset + chunks[tick % chunks.length]!)
      offset += text.length
      state = streamReducer(state, { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text } } as StreamEvent)
      view.rerender(tree())
    }
    const queued = [...frames.values()]
    frames.clear()
    act(() => queued.forEach(cb => cb(tick * 16)))
    await Promise.resolve()
    timeline.push(view.container.textContent)
  }
  view.rerender(tree(true))
  timeline.push(view.container.textContent)
  expect(view.container.querySelectorAll('[data-blink-ready]')).toHaveLength(2)
  expect(timeline.at(-1)).toContain('Sidste linje.')
  expect(timeline.some(t => t?.includes('jarvis-ui'))).toBe(false)
  if (enabled) expect(animate).toHaveBeenCalled()
  view.unmount()
  return timeline
}

it.each([[1],[11,2,37,8],[svar.length]].map(chunks => ({ chunks })))(
  'keeps the same visible text at every 16ms tick and flush with SSE chunks $chunks',
  async ({ chunks }) => {
    const baseline = await replay(chunks, false)
    expect(await replay(chunks, true)).toEqual(baseline)
  },
)
