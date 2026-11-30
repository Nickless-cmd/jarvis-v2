import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { RAEKKE_KEY } from '../../lib/visningsPref'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/usePacedBlocks', () => ({ usePacedBlocks: () => shown }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => shown }))
const tool: ContentBlock = { type: 'tool_use', id: 'round', name: 'read_file', input: { path: 'a' }, status: 'running' }
it.each([false, true])('rundelinjen ejes af livscyklussen — pacerens skjul-signal roerer den ikke (after answer=%s)', (afterAnswer) => {
  localStorage.setItem(RAEKKE_KEY, '1')
  const answer: ContentBlock = { type: 'text', text: 'Resultatet.', code_answer_protocol: 1, code_answer_start: true }
  const synthesis: ContentBlock = { type: 'text', text: 'Den lange syntese er stadig ved at blive vist.', code_answer_protocol: 1, phase: 'commentary' }
  const blocks = [...(afterAnswer ? [answer] : []), tool, synthesis]
  shown = [...(afterAnswer ? [answer] : []), tool, { ...synthesis, text: 'Den' }]
  const { container, rerender } = render(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={blocks} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)

  // 30/11-2026: her stod `toHaveAttribute('data-pacing-skjult')`. Den forventning
  // er fra FOER lifecycle-kontrakten (163478516): rundelinjen er den autoritative
  // praesentationsenhed, og dens synlighed ejes af `data-round-state` — ikke af
  // pacerens skjul-signal. Soester-testen i RaekkeTranskript.test.tsx siger det
  // samme: «lader rundens livscyklus vaere uafhaengig af pacerens skjul-signal».
  // Det der stadig skal maales er KONTINUITETEN: samme node gennem hele forloebet,
  // og den rigtige plads i forhold til svaret.
  const round = container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]')
  expect(round).not.toBeNull()
  expect(round).not.toHaveAttribute('data-pacing-skjult')
  expect(Boolean(round!.closest('.rv-sen-runde'))).toBe(afterAnswer)

  // Paceren indhenter resten — noden skal overleve det, ikke remountes.
  shown = blocks
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  const efterIndhentning = container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]')
  expect(efterIndhentning).toBe(round)
  expect(efterIndhentning).not.toHaveAttribute('data-pacing-skjult')

  // Endnu et vaerktoejskald uden tekst imellem hoerer til SAMME arbejdsrunde
  // (runder er praesentationsenheden, ikke det enkelte kald). Linjen skal derfor
  // fortsat vaere den SAMME node — ikke rives ned og bygges op igen.
  const naeste: ContentBlock = { type: 'tool_use', id: 'naeste', name: 'bash', input: {}, status: 'running' }
  shown = [...blocks, naeste]
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks, naeste]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  expect(container.contains(round)).toBe(true)
  expect(container.querySelector('.rv-arbejdsrunde[data-aktiv-runde]')).toBe(round)
})
