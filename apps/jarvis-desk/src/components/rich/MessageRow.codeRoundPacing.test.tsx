import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { RAEKKE_KEY } from '../../lib/visningsPref'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/usePacedBlocks', () => ({ usePacedBlocks: () => shown }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => shown }))
const tool: ContentBlock = { type: 'tool_use', id: 'round', name: 'read_file', input: { path: 'a' }, status: 'running' }
it.each([false, true])('the active round fades with synthesis pacing (after answer=%s)', (afterAnswer) => {
  localStorage.setItem(RAEKKE_KEY, '1')
  const answer: ContentBlock = { type: 'text', text: 'Resultatet.', code_answer_protocol: 1, code_answer_start: true }
  const synthesis: ContentBlock = { type: 'text', text: 'Den lange syntese er stadig ved at blive vist.', code_answer_protocol: 1, phase: 'commentary' }
  const blocks = [...(afterAnswer ? [answer] : []), tool, synthesis]
  shown = [...(afterAnswer ? [answer] : []), tool, { ...synthesis, text: 'Den' }]
  const { container, rerender } = render(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={blocks} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  // INGEN TÆRSKEL (målt 28/11-2026). Linjen viger i SAMME frame som syntesen
  // begynder at skrive — synligheden er livscyklussen, ikke et ur. En
  // 420 ms-tærskel kunne ikke skelne en kort pause mellem to deltas fra en
  // afsluttet syntese: gik der 500 eller 1.500 ms, fadede linjen ind midt i
  // syntesen.
  const round = container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]')!
  expect(round).not.toBeNull()
  expect(round).toHaveAttribute('data-pacing-skjult')
  expect(Boolean(round.closest('.rv-sen-runde'))).toBe(afterAnswer)
  // Paceren indhenter resten — men syntesen er den SIDSTE blok og kan stadig
  // modtage deltas. «Paceren har indhentet det modtagne» er derfor ikke det
  // samme som «syntesen er færdig» (målt 28/11-2026 i Chromium: i den
  // virkelige delta-ankomst faldt gaten i pausen mellem to deltas, og
  // rundelinjen stod fuldt synlig — o=1,00 — gennem resten af syntesen).
  shown = blocks
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  expect(container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]'))
    .toHaveAttribute('data-pacing-skjult')

  // Næste runde ankommer: syntesen er færdig, og linjen vender tilbage i
  // samme frame — der er ingen tærskel at vente på.
  const naeste: ContentBlock = { type: 'tool_use', id: 'naeste', name: 'bash', input: {}, status: 'running' }
  shown = [...blocks, naeste]
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks, naeste]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  expect(container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]'))
    .not.toHaveAttribute('data-pacing-skjult')
})
