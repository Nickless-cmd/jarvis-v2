import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import type { ContentBlock } from '../../lib/sseProtocol'
let shown: ContentBlock[] = []
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: () => shown }))
// Handoff and continuity requirements now live in UnifiedFold.frontier.test.tsx,
// covering early and late work in both modes.
it('en TOM tekstblok faar ikke den aktive linje til at fade — syntesen har intet indhold endnu', () => {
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
