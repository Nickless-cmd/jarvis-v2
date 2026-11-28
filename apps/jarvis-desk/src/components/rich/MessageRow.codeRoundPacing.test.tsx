import { act, render } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { RAEKKE_KEY } from '../../lib/visningsPref'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/usePacedBlocks', () => ({ usePacedBlocks: () => shown }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => shown }))
afterEach(() => vi.useRealTimers())
const tool: ContentBlock = { type: 'tool_use', id: 'round', name: 'read_file', input: { path: 'a' }, status: 'running' }
it.each([false, true])('the active round fades with synthesis pacing (after answer=%s)', (afterAnswer) => {
  vi.useFakeTimers()
  localStorage.setItem(RAEKKE_KEY, '1')
  const answer: ContentBlock = { type: 'text', text: 'Resultatet.', code_answer_protocol: 1, code_answer_start: true }
  const synthesis: ContentBlock = { type: 'text', text: 'Den lange syntese er stadig ved at blive vist.', code_answer_protocol: 1, phase: 'commentary' }
  const blocks = [...(afterAnswer ? [answer] : []), tool, synthesis]
  shown = [...(afterAnswer ? [answer] : []), tool, { ...synthesis, text: 'Den' }]
  const { container, rerender } = render(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={blocks} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  act(() => vi.advanceTimersByTime(421))
  const round = container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]')!
  expect(round).not.toBeNull()
  expect(round).toHaveAttribute('data-pacing-skjult')
  expect(Boolean(round.closest('.rv-sen-runde'))).toBe(afterAnswer)
  // Paceren indhenter resten — men syntesen er den SIDSTE blok og kan stadig
  // modtage deltas. «Paceren har indhentet det modtagne» er derfor ikke det
  // samme som «syntesen er færdig» (målt 28/11-2026 i Chromium: i den
  // virkelige delta-ankomst faldt gaten i pausen mellem to deltas, og
  // rundelinjen stod fuldt synlig — o=1,00 — gennem resten af syntesen, mens
  // 420 ms-tærsklen aldrig fik lov at fyre). Linjen bliver derfor skjult indtil
  // den næste bloktype følger efter syntesen, eller turen slutter.
  shown = blocks
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  expect(container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]'))
    .toHaveAttribute('data-pacing-skjult')

  // Næste runde ankommer: syntesen er færdig, og linjen vender tilbage —
  // efter tærsklen, som nu gælder begge veje (se `usePacingWorkLine`).
  const naeste: ContentBlock = { type: 'tool_use', id: 'naeste', name: 'bash', input: {}, status: 'running' }
  shown = [...blocks, naeste]
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks, naeste]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  act(() => vi.advanceTimersByTime(421))
  expect(container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]'))
    .not.toHaveAttribute('data-pacing-skjult')
})
