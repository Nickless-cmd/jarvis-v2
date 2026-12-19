import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { FoldScenarie } from '../../test-support/FoldScenarie'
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
    const { container } = render(<FoldScenarie blocks={blocks} streaming />)

    // Scenariet skal være ægte: der findes en runde på HVER side af grænsen.
    // Ellers måler testen ingenting, og en grøn vagt ville være tom.
    const runder = container.querySelectorAll('.rv-arbejdsrunde')
    expect(runder.length).toBe(2)

    // Præcis én må bære aktiv-markeringen — den seneste.
    expect(container.querySelectorAll('[data-aktiv-runde]')).toHaveLength(1)
    expect(runder[1]).toHaveAttribute('data-aktiv-runde')
    expect(runder[0]).not.toHaveAttribute('data-aktiv-runde')
  })

  /** Code mode: kald → kort tekst → tænkning.
   *
   *  Målt 6/12-2026 (Bjørn: «working steps og tænker burde være en og samme
   *  linje … det burde ikk efterlade 2 aktive på samme tid»). To linjer stod
   *  med hvert sit ikon og hvert sit ur.
   *
   *  Årsagen: teksten er tagget med rundens EGET `roundKey`, så
   *  `efterfoelgerSynlig` springer den over som rundens egen blok — og
   *  tænkeblokken springes over med vilje (chat-laget bærer den på samme
   *  linje). Den forrige linje fik derfor aldrig sin overdragelse, og
   *  `aktivRunde = !codeClosing` meldte den som aktiv oveni den nye.
   *
   *  Vagten kræver `runtimeBlokke`: uden den rammes chat-grenen, og så måler
   *  testen ingenting af det der gik i stykker. */
  it('code mode: kun den aktuelle linje er aktiv når efterfølgeren kun tænker', () => {
    const blocks: ContentBlock[] = [
      { type: 'tool_use', id: 't1', name: 'read_file', input: {}, status: 'done', roundKey: 'r1', roundComplete: true },
      { type: 'text', text: 'Jeg fandt sporet.', phase: 'commentary', roundKey: 'r1' },
      { type: 'thinking', thinking: 'Lad mig se hvor værnet sidder', roundKey: 'r2' },
    ]
    const { container } = render(
      <FoldScenarie blocks={blocks} streaming runtimeBlokke={blocks} />,
    )

    const runder = [...container.querySelectorAll('.rv-arbejdsrunde')]
    // Scenariet skal være ægte: der ER to linjer. Ellers er vagten tom.
    expect(runder).toHaveLength(2)

    expect(container.querySelectorAll('[data-aktiv-runde]')).toHaveLength(1)
    expect(runder[1]).toHaveAttribute('data-aktiv-runde')
    expect(runder[0]).not.toHaveAttribute('data-aktiv-runde')
    // Historikken må heller ikke melde 'active' i DOM'en — CSS'en maler på den.
    expect(runder[0]).toHaveAttribute('data-round-state', 'settled')
    expect(runder[1]).toHaveAttribute('data-round-state', 'active')
  })
})
