import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { RAEKKE_KEY } from '../../lib/visningsPref'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/usePacedBlocksH80', () => ({ usePacedBlocksH80: () => shown }))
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

  // Endnu et værktøjskald uden tekst imellem hører til en NY runde — syntesen
  // lukkede den forrige. Noden skal overleve (ikke rives ned og bygges op
  // igen), men den er ikke længere den aktive: præcis ÉN linje må fremstå
  // aktiv. Her stod før `toBe(round)` på den aktive linje, hvilket krævede at
  // den FORRIGE runde blev ved med at være aktiv mens den næste opstod —
  // præcis den dobbelt-aktive tilstand (målt 30/11-2026).
  const naeste: ContentBlock = { type: 'tool_use', id: 'naeste', name: 'bash', input: {}, status: 'running' }
  shown = [...blocks, naeste]
  rerender(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={[...blocks, naeste]} runId={`run-${afterAnswer}`} turId={`turn-${afterAnswer}`} />)
  expect(container.contains(round)).toBe(true)
  expect(round).not.toHaveAttribute('data-aktiv-runde')
  const aktive = container.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]')
  expect(aktive).toHaveLength(1)
  expect(aktive[0]).not.toBe(round)
})

it('en TOM tekstblok faar ikke den aktive linje til at fade — syntesen har intet indhold endnu', () => {
  localStorage.setItem(RAEKKE_KEY, '1')
  const r1: ContentBlock = { type: 'tool_use', id: 'r1', name: 'bash', input: {}, status: 'done', result: 'ok', roundComplete: true }
  const synA: ContentBlock = { type: 'text', text: 'Første syntese er landet.', code_answer_protocol: 1, phase: 'commentary' }
  const r2: ContentBlock = { type: 'tool_use', id: 'r2', name: 'bash', input: {}, status: 'done', result: 'ok', roundComplete: true }
  const synB_tom: ContentBlock = { type: 'text', text: '', code_answer_protocol: 1, phase: 'commentary' }
  // 01/12-2026 (Bjørn: «den aktive forlader for hurtigt — for lang tid inden
  // syntesen starter»): `sidsteErTekst` var sand ogsaa for en TOM tekstblok, saa
  // en signal-blok uden indhold fik linjen til at fade FØR syntesen skrev sig.
  // Indhold er nu et krav: r2's syntese (tom) er endnu ikke begyndt, saa r2's
  // linje skal staa aktiv.
  const blocks = [r1, synA, r2, synB_tom]
  shown = blocks
  const { container } = render(<MessageRow presentation="code" role="assistant" density="compact" streaming
    blocks={blocks} runId="run-tom-syntese" turId="turn-tom-syntese" />)
  const aktive = container.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]')
  expect(aktive).toHaveLength(1)
  expect(aktive[0]?.getAttribute('data-round-id')).toBe('runde:r2')
})
