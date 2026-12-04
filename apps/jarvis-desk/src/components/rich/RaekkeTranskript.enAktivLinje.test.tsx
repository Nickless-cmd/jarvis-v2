import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { RaekkeTranskript } from './RaekkeTranskript'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../lib/useChatPacedBlocks', () => ({
  useChatPacedBlocks: (blocks: ContentBlock[]) => blocks,
}))

const kald = (id: string, name: string, status: 'running' | 'done'): ContentBlock =>
  ({ type: 'tool_use', id, name, input: {}, status })

/** Turen har ÉT ansigt: én aktiv rundelinje — ikke én pr. side af skillelinjen.
 *
 *  Målt 4/12-2026 (Bjørn: «den aktive runde linje i bunden opstår 2 gange og
 *  det sker random»). `aktivRundeIndex` (sidste runde i folden) og
 *  `aktivSvarRundeIndex` (sidste runde efter svaret) blev beregnet uafhængigt,
 *  så en runde på hver side af grænsen begge meldte sig som aktiv — med hvert
 *  sit ur. Det så random ud, fordi grænsen flytter sig når der lander tekst
 *  mellem to kald.
 */
describe('RaekkeTranskript — præcis én aktiv rundelinje', () => {
  it('lader kun den seneste runde være aktiv når der er runder på begge sider', () => {
    const blocks: ContentBlock[] = [
      kald('t1', 'read_file', 'running'),
      { type: 'text', text: 'Jeg fandt næste spor.' },
      kald('t2', 'edit_file', 'running'),
    ]
    const { container } = render(<RaekkeTranskript blocks={blocks} streaming />)

    // Scenariet skal være ægte: der findes en runde på HVER side af grænsen.
    // Ellers måler testen ingenting, og en grøn vagt ville være tom.
    const runder = container.querySelectorAll('.rv-arbejdsrunde')
    expect(runder.length).toBe(2)

    // Præcis én må bære aktiv-markeringen — den seneste.
    expect(container.querySelectorAll('[data-aktiv-runde]')).toHaveLength(1)
    expect(runder[1]).toHaveAttribute('data-aktiv-runde')
    expect(runder[0]).not.toHaveAttribute('data-aktiv-runde')
  })
})
