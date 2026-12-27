import { fireEvent, render, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { FoldScenarie } from '../../test-support/FoldScenarie'
import type { ContentBlock } from '../../lib/sseProtocol'

// The supplied blocks are the visible frontier for these round identity
// assertions; the pacer's real timing has its own focused tests.
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))

const R = (n: number) => `run:round:${n}`
const tænk = (key: string, seconds?: number, blokId = `t-${key}-${seconds ?? 'aaben'}`): ContentBlock =>
  ({ type: 'thinking', thinking: 'x', blokId, roundKey: key, ...(seconds != null ? { seconds } : {}) }) as ContentBlock
const tekst = (key: string, text = 'Syntese', blokId = `s-${key}`): ContentBlock =>
  ({ type: 'text', text, phase: 'commentary', code_answer_protocol: 1, blokId, roundKey: key }) as ContentBlock
const kald = (id: string, key: string, over: Record<string, unknown> = {}): ContentBlock =>
  ({ type: 'tool_use', id, name: 'bash', input: { command: id }, status: 'running', roundKey: key, ...over }) as ContentBlock

const runder = (c: HTMLElement) => Array.from(c.querySelectorAll('.rv-arbejdsrunde'))

describe('autoritativ rundeidentitet i præsentationen', () => {
  it('thinking → tekst → thinking → kald → resultat i samme runde: én node, samme nøgle, intet flyttes', async () => {
    const steps: ContentBlock[][] = [
      [tænk(R(0), undefined, 'T1')],
      [tænk(R(0), 1, 'T1'), tekst(R(0))],
      [tænk(R(0), 1, 'T1'), tekst(R(0)), tænk(R(0), undefined, 'T2')],
      [tænk(R(0), 1, 'T1'), tekst(R(0)), tænk(R(0), 1, 'T2'), kald('c0', R(0))],
      [tænk(R(0), 1, 'T1'), tekst(R(0)), tænk(R(0), 1, 'T2'), kald('c0', R(0), { status: 'done', roundComplete: true })],
    ]
    const { container, rerender } = render(<FoldScenarie blocks={steps[0]!} runtimeBlokke={steps[0]!} streaming />)
    const node = runder(container)[0]!
    const key = node.getAttribute('data-round-id')
    expect(key).toBe(`runde:${R(0)}`)
    expect(node).toHaveAttribute('data-aktiv-runde')                   // thinking er aktivitet uden et kald
    const syntese = () => container.querySelector('.rv-mellem')
    let synteseNode: Element | null = null
    for (const blocks of steps.slice(1)) {
      rerender(<FoldScenarie blocks={blocks} runtimeBlokke={blocks} streaming />)
      expect(runder(container)).toHaveLength(1)
      expect(runder(container)[0]).toBe(node)                          // samme node: ikke genmonteret
      expect(node.getAttribute('data-round-id')).toBe(key)             // samme nøgle
      if (syntese()) { synteseNode ??= syntese(); expect(syntese()).toBe(synteseNode) } // tekst står, flyttes ikke
    }
    expect(node).toHaveAttribute('data-mechanical-complete', 'true')
    expect(node).toHaveAttribute('data-aktiv-runde')                   // ingen efterfølger endnu: runtime siger stadig aktiv
  })

  it('en tænke-linje fortsætter som kaldslinje med samme node', () => {
    const a = [tænk(R(1))]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    const node = runder(container)[0]!
    const b = [tænk(R(1), 2), kald('c1', R(1))]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming />)
    expect(runder(container)).toEqual([node])
  })

  it('runder uden tekst imellem er ÉN linje (en strækning); tekst imellem deler linjen', () => {
    const b = [kald('a', R(0)), kald('b', R(0)), kald('c', R(1))]
    const { container, rerender } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming />)
    expect(runder(container).map((n) => n.getAttribute('data-round-id'))).toEqual([`runde:${R(0)}`])
    // identiteten er stadig pr. runde: tekst (en syntese) imellem giver to linjer
    const med = [kald('a', R(0)), tekst(R(1), 'Syntese'), kald('c', R(1))]
    rerender(<FoldScenarie blocks={med} runtimeBlokke={med} streaming />)
    expect(runder(container).map((n) => n.getAttribute('data-round-id'))).toEqual([`runde:${R(0)}`, `runde:${R(1)}`])
  })

  it('en runde der afsluttes BAG fronten: er den strækning der præsenteres → AKTIV (med runtime mekanisk færdig) indtil efterfølgerens første tegn er synligt', async () => {
    const fuld = [tekst(R(0), 'Første syntese'), kald('c0', R(0), { status: 'done', roundComplete: true }), tænk(R(1), 1), tekst(R(1), 'Anden syntese'),
      kald('c1', R(1), { status: 'done', roundComplete: true }), tænk(R(2))]
    // Visningen er nået til første syntese; kaldet c0 står bag fronten, og runtime er for længst videre.
    const vist = fuld.slice(0, 1)
    const { container, rerender } = render(<FoldScenarie blocks={vist} runtimeBlokke={fuld} streaming />)
    expect(runder(container)).toHaveLength(0)
    // Fronten når kaldet: runden fødes. Runtime siger den er afsluttet (efterfølger MODTAGET), men efterfølgeren er ikke SYNLIG: linjen er det brugeren præsenteres for.
    // (Før 2/12-2026 stod her `not.toHaveAttribute('data-aktiv-runde')`: «ingen foregiven aktivitet for runder afsluttet bag fronten». Den kontrakt tog modtagelse for
    // synlighed og gav runder der aldrig blev aktive; historik og replay holdes afsluttede af `streaming` og `efterfoelgerSynlig`, se «aktiv = …» nedenfor.)
    rerender(<FoldScenarie blocks={fuld.slice(0, 2)} runtimeBlokke={fuld} streaming />)
    const r = runder(container)[0]!
    expect(r).toHaveAttribute('data-aktiv-runde')
    expect(r).toHaveAttribute('data-mechanical-complete', 'true')
    // Efterfølgerens første synlige tegn (næste syntese) → visuel overdragelse.
    rerender(<FoldScenarie blocks={fuld.slice(0, 4)} runtimeBlokke={fuld} streaming />)
    expect(r).not.toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(r).toHaveAttribute('data-round-state', 'settled'))
  })

  it('runtime-tilstanden ejer aktiviteten, ikke de viste blokke: åben tænkning bag fronten holder runden aktiv', () => {
    const fuld = [kald('c0', R(0), { status: 'done', roundComplete: true }), tænk(R(0))] // tankeblokken ligger bag fronten
    // Pacerens skjul-signal er sandt (en tekst skrives): det må ikke lukke en runde hvor runtime stadig tænker.
    const { container } = render(<FoldScenarie blocks={fuld.slice(0, 1)} runtimeBlokke={fuld} streaming skjulAktivRunde />)
    expect(runder(container)[0]).toHaveAttribute('data-aktiv-runde')
  })

  it('tekst før første kald er arbejde og skifter ikke ejerskab når kaldet kommer', () => {
    const a = [tekst(R(0), 'Jeg læser filen.')]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    const syntese = container.querySelector('.rv-mellem')
    expect(syntese).not.toBeNull()                                       // arbejde, ikke svar
    expect(container.querySelector('.rv-svar-tekst')).toBeNull()
    const b = [...a, kald('c0', R(0))]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming />)
    expect(container.querySelector('.rv-mellem')).toBe(syntese)          // samme node: intet retrospektivt skifte
  })

  it('NEGATIV KONTROL: uden runtime-tilstand (udledt/ældre) bruges den gamle opførsel, ikke den nye', () => {
    // Samme sekvens uden roundKey og uden runtimeBlokke: runden grupperes efter tekst (to linjer), som før.
    const udenNoegler: ContentBlock[] = [{ type: 'thinking', thinking: 'x', seconds: 1 }, { type: 'text', text: 'S', phase: 'commentary' },
      { type: 'tool_use', id: 'c0', name: 'bash', input: {}, status: 'done' }]
    const { container } = render(<FoldScenarie blocks={udenNoegler} streaming />)
    expect(runder(container).length).toBe(2)
    expect(runder(container).every((n) => !(n.getAttribute('data-round-id') ?? '').includes(':round:'))).toBe(true)
  })

  it('OVERDRAGELSEN følger efterfølgerens første SYNLIGE tegn, ikke dens modtagelse', async () => {
    // Runden har været aktiv (tænkning). Runtime modtager kald, resultat og efterfølgerens tekst, mens visningen endnu viser rundens egen tekst.
    const fuld = [tænk(R(0)), tekst(R(0), 'Rundens egen lange tekst'), kald('c0', R(0), { status: 'done', roundComplete: true }), tekst(R(1), 'Efterfølger')]
    const visning = [tænk(R(0)), tekst(R(0), 'Rundens egen')]
    const { container, rerender } = render(<FoldScenarie blocks={[tænk(R(0))]} runtimeBlokke={[tænk(R(0))]} streaming />)
    const node = runder(container)[0]!
    expect(node).toHaveAttribute('data-aktiv-runde')
    // Den synlige syntese har overdraget den første linje; den må ikke genmonteres.
    rerender(<FoldScenarie blocks={[tænk(R(0), 1), tekst(R(0), 'Rundens egen')]} runtimeBlokke={fuld.map((b, i) => (i === 0 ? tænk(R(0), 1) : b))} streaming />)
    expect(runder(container)[0]).toBe(node)
    expect(node).not.toHaveAttribute('data-aktiv-runde')
    // Efterfølgerens FØRSTE tegn frigives: nu begynder overdragelsen.
    const med = [tænk(R(0), 1), tekst(R(0)), kald('c0', R(0), { status: 'done', roundComplete: true }), tekst(R(1), 'E')]
    rerender(<FoldScenarie blocks={med} runtimeBlokke={med} streaming />)
    expect(node).not.toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(node).toHaveAttribute('data-round-state', 'settled'))
    expect(visning.length).toBe(2)
  })

  // ── Aktiv = den arbejdsstrækning brugeren AKTUELT præsenteres for (2/12-2026, målt i den rigtige app) ──────────────────────────────────────────────
  // Baseline (tur med 7 runder, 69 s): runde 1-4 fødtes afsluttede og var ALDRIG aktive, fordi runtime var en runde foran den visuelle front da linjen blev
  // født; 29,6 s af turen havde ingen aktiv linje. Reglen «født afsluttet hvis runtime allerede er videre» tog modtagelse for synlighed. Aktivitet følger nu
  // den VISUELLE front: en linje er aktiv mens turen kører og dens efterfølgers første synlige tegn ikke er set. Historik (turen kører ikke), replay (efterfølgeren
  // er synlig) og en linje født med synlig efterfølger er stadig afsluttede.
  describe('aktiv = den strækning brugeren præsenteres for, ikke hvad runtime allerede er nået til', () => {
    const fuld = [kald('c0', R(0), { status: 'done', roundComplete: true }), tekst(R(1), 'Næste syntese')]

    it('RUNTIME FORAN FRONTEN: efterfølgeren findes i runtime men er ikke synlig → linjen fødes AKTIV og overdrager først ved efterfølgerens første synlige tegn', async () => {
      const { container, rerender } = render(<FoldScenarie blocks={[fuld[0]!]} runtimeBlokke={fuld} streaming />)
      const node = runder(container)[0]!
      expect(node).toHaveAttribute('data-aktiv-runde')
      rerender(<FoldScenarie blocks={fuld} runtimeBlokke={fuld} streaming />)     // efterfølgerens første tegn bliver synligt
      expect(node).not.toHaveAttribute('data-aktiv-runde')
      await waitFor(() => expect(node).toHaveAttribute('data-round-state', 'settled'))
    })

    it('HISTORISK INDLÆSNING: turen kører ikke → ingen falsk aktiv linje', () => {
      const { container } = render(<FoldScenarie blocks={[fuld[0]!]} runtimeBlokke={fuld} streaming={false} />)
      fireEvent.click(container.querySelector('.rv-tur')!)
      expect(container.querySelector('[data-aktiv-runde]')).toBeNull()
    })

    it('EFTERFØLGER SYNLIG VED FØDSLEN: en lovlig, øjeblikkelig overdragelse — ingen foregiven aktivitet', () => {
      const { container } = render(<FoldScenarie blocks={fuld} runtimeBlokke={fuld} streaming />)
      expect(runder(container)[0]).not.toHaveAttribute('data-aktiv-runde')
    })

    it('REPLAY/RECONNECT: alle blokke er synlige på én gang → kun den sidste strækning er aktiv', () => {
      const alt = [kald('c0', R(0), { status: 'done', roundComplete: true }), tekst(R(1), 'Mellem'), kald('c1', R(1), { status: 'running' })]
      const { container } = render(<FoldScenarie blocks={alt} runtimeBlokke={alt} streaming />)
      const linjer = runder(container)
      expect(linjer).toHaveLength(2)
      expect(linjer[0]).not.toHaveAttribute('data-aktiv-runde')
      expect(linjer[1]).toHaveAttribute('data-aktiv-runde')
    })

    it('den sene linje fortæller hvad den præsenterer: kaldets egen beskrivelse, ikke «Tænker»', () => {
      const { container } = render(<FoldScenarie blocks={[fuld[0]!]} runtimeBlokke={fuld} streaming />)
      expect(runder(container)[0]!.textContent).not.toContain('Tænker')
      expect(runder(container)[0]!.textContent).toMatch(/bash|Kører|kommando/i)
    })
  })

})

describe('working step vises kun på sin egen rundelinje', () => {
  it('en anden rundes beskrivelse vises ikke på den aktive linje; rundens egen vises', async () => {
    const b = [kald('c0', R(0), { status: 'running' })]
    const { container, rerender } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser server.py" workingStepRunde={R(0)} />)
    await waitFor(() => expect(runder(container)[0]!.textContent).toContain('Læser server.py'))
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Forsinket fra en anden runde" workingStepRunde={R(5)} />)
    expect(runder(container)[0]!.textContent).not.toContain('Forsinket fra en anden runde')
  })
})

describe('nutid → datid følger den visuelle overdragelse', () => {
  it('en runde uden synligt kald står i nutid («Tænker») mens den er aktiv og i datid («Tænkte») når overdragelsen er sket', async () => {
    const aktiv = [tænk(R(0))]
    const { container, rerender } = render(<FoldScenarie blocks={aktiv} runtimeBlokke={aktiv} streaming />)
    const node = runder(container)[0]!
    await waitFor(() => expect(node.textContent).toContain('Tænker'))
    const efter = [tænk(R(0), 2), tekst(R(1), 'Efterfølger')]
    rerender(<FoldScenarie blocks={efter} runtimeBlokke={efter} streaming />)
    await waitFor(() => expect(node).toHaveAttribute('data-round-state', 'settled'))
    expect(node.textContent).toContain('Tænkte')
    expect(node.textContent).not.toMatch(/Tænker(?!\w)/)
  })
})

describe('produktionsstandard for working-step-crossfaden (ingen localStorage-tilvalg)', () => {
  const titel = (c: HTMLElement) => c.querySelector('.rv-arbejdsrunde .rv-titelCrossfadeTekst') as HTMLElement
  it('den aktive rundelinje i Code Mode bruger det sidelæns glid som standard', async () => {
    localStorage.removeItem('jarvis-desk:titel-crossfade')
    const b = [kald('c0', R(0), { status: 'running' })]
    const { container, rerender } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser kildefilerne" workingStepRunde={R(0)} />)
    // Only characters actually shown may become the outgoing label.
    await waitFor(() => expect(titel(container)).toHaveTextContent('Læser kildefilerne'), { timeout: 2500 })
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Kører testsuiten" workingStepRunde={R(0)} />)
    expect(titel(container)).toHaveAttribute('data-titel-skift', 'stor')
    expect(titel(container)).not.toHaveAttribute('data-crossfade')
    expect(container.querySelector('.rv-arbejdsrunde .rv-titelGlid')).toHaveAttribute('data-forrige', 'Læser kildefilerne')
  })
  it('«organisk» er stadig valgbar og glider da ikke', () => {
    localStorage.setItem('jarvis-desk:titel-crossfade', 'organisk')
    try {
      const b = [kald('c0', R(0), { status: 'running' })]
      const { container, rerender } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser kildefilerne" workingStepRunde={R(0)} />)
      rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Kører testsuiten" workingStepRunde={R(0)} />)
      expect(container.querySelector('.rv-arbejdsrunde .rv-titelGlid')).toBeNull()
      expect(titel(container)).toHaveAttribute('data-titel-skift', 'stor')
    } finally { localStorage.removeItem('jarvis-desk:titel-crossfade') }
  })
  it('kun et eksplicit «original» (test/regression) vælger den oprindelige', () => {
    localStorage.setItem('jarvis-desk:titel-crossfade', 'original')
    try {
      const b = [kald('c0', R(0), { status: 'running' })]
      const { container, rerender } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser kildefilerne" workingStepRunde={R(0)} />)
      rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Kører testsuiten" workingStepRunde={R(0)} />)
      expect(titel(container)).toHaveAttribute('data-crossfade')
    } finally { localStorage.removeItem('jarvis-desk:titel-crossfade') }
  })
})

describe('den aktive rundelinje bærer tænkningen mellem working steps (ingen separat «Tænker»-linje)', () => {
  const fuldTekst = (n: number, t: string) => ({ ...tekst(R(n), t) }) as ContentBlock
  it('næste rundes tænkning får ingen egen linje: den forrige linje står aktiv og beholder sit seneste step til syntesen begynder', async () => {
    const r0 = [kald('c0', R(0), { status: 'done', roundComplete: true })]
    const { container, rerender } = render(<FoldScenarie blocks={[kald('c0', R(0), { status: 'running' })]} runtimeBlokke={[kald('c0', R(0), { status: 'running' })]} streaming workingStep="Læser kildefilerne" workingStepRunde={R(0)} />)
    const node = runder(container)[0]!
    await waitFor(() => expect(node.textContent).toContain('Læser kildefilerne'))
    // kaldet er færdigt, og modellen tænker videre (runde 1, endnu uden kald og tekst): steppet STÅR, «Tænker» vises ikke
    const tankt = [...r0, tænk(R(1))]
    rerender(<FoldScenarie blocks={tankt} runtimeBlokke={tankt} streaming />)
    expect(runder(container)).toHaveLength(1)                       // ingen separat tænke-linje
    expect(runder(container)[0]).toBe(node)
    expect(node).toHaveAttribute('data-aktiv-runde')                // linjen er stadig aktiv
    expect(node.textContent).toContain('Læser kildefilerne')        // og står på det seneste step
    expect(node.textContent).not.toContain('Tænker')
    // syntesen (runde 1's tekst) begynder at blive vist: nu overdrager linjen
    const syn = [...tankt, fuldTekst(1, 'Syntese')]
    rerender(<FoldScenarie blocks={syn} runtimeBlokke={syn} streaming />)
    await waitFor(() => expect(node).toHaveAttribute('data-round-state', 'settled'))
    expect(runder(container)).toHaveLength(1)                       // INGEN pladsholder: næste linje fødes først ved dens første kald
    // runde 1's kald kommer: dens linje opstår EFTER syntesen med sit working step, den forrige står uændret
    const kaldR1 = [...syn, kald('c1', R(1), { status: 'running' })]
    rerender(<FoldScenarie blocks={kaldR1} runtimeBlokke={kaldR1} streaming workingStep="Kører testsuiten" workingStepRunde={R(1)} />)
    const linjer = runder(container)
    expect(linjer).toHaveLength(2)
    expect(linjer[0]).toBe(node)
    const syntese = container.querySelector('.rv-mellem')!
    expect(node.compareDocumentPosition(syntese) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()      // linje 0 før syntesen
    expect(syntese.compareDocumentPosition(linjer[1]!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy() // linje 1 efter syntesen
    await waitFor(() => expect(linjer[1]!.textContent).toContain('Kører testsuiten'))
    expect(linjer[1]).toHaveAttribute('data-aktiv-runde')
  })

  it('working step 1 → tænker → working step 2 uden syntese imellem: ÉN linje, titlen følger det kald der kører', async () => {
    const a = [kald('c0', R(0), { status: 'done', roundComplete: true }), tænk(R(1))]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    expect(runder(container)).toHaveLength(1)
    const node = runder(container)[0]!
    const b = [...a, kald('c1', R(1), { status: 'running' })]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Kører bash 1" workingStepRunde={R(1)} />)
    expect(runder(container)).toHaveLength(1)
    expect(runder(container)[0]).toBe(node)
    expect(node).toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(node.textContent).toContain('Kører bash 1'))
  })

  it('tænkning i turens allerførste runde har sin egen linje (der er ingen forrige at bære den)', () => {
    const a = [tænk(R(0))]
    const { container } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    expect(runder(container)).toHaveLength(1)
  })
})


describe('rundeuret i den aktive linje', () => {
  const ur = (c: HTMLElement) => c.querySelector('.rv-arbejdsrunde .rv-rundeur')?.textContent ?? ''
  it('fortsætter mens modellen tænker mellem working steps (kaldet er færdigt, linjen er stadig aktiv) og fryser først ved overdragelsen', async () => {
    const taenker = [kald('c0', R(0), { status: 'done', roundComplete: true }), tænk(R(1))]
    const { container, rerender } = render(<FoldScenarie blocks={taenker} runtimeBlokke={taenker} streaming elapsedMs={3000} />)
    const foer = ur(container)
    expect(foer).toContain('3')
    rerender(<FoldScenarie blocks={taenker} runtimeBlokke={taenker} streaming elapsedMs={9000} />)
    expect(ur(container)).toContain('9')           // uret fortsatte
    expect(ur(container)).not.toBe(foer)
    // overdragelsen (efterfølgerens tekst) fryser uret
    const syn = [...taenker, tekst(R(1), 'Syntese')]
    rerender(<FoldScenarie blocks={syn} runtimeBlokke={syn} streaming elapsedMs={12000} />)
    await waitFor(() => expect(runder(container)[0]).toHaveAttribute('data-round-state', 'settled'))
  })
})

describe('sene runder (efter at svaret er begyndt) bærer tænkningen i den aktive linje', () => {
  const svarStart = { ...tekst(R(0), 'Mellembesked'), code_answer_start: true, code_answer_protocol: 1 } as ContentBlock
  const sene = (c: HTMLElement) => Array.from(c.querySelectorAll('.chat-flow-runde[data-plassering=efter] .rv-arbejdsrunde'))
  it('sene tekstløse runder deler én aktiv arbejdsstrækning', () => {
    const b = [svarStart, kald('c1', R(1), { status: 'done', roundComplete: true }), kald('c2', R(2), { status: 'done', roundComplete: true }), tænk(R(3))]
    const { container } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming />)
    expect(sene(container)).toHaveLength(1)
    expect(sene(container).filter(r => r.hasAttribute('data-aktiv-runde'))).toHaveLength(1)
    const sidste = sene(container)[0]!
    expect(sidste).toHaveAttribute('data-aktiv-runde')
  })
  it('når næste tekstløse rundes kald kommer, opdateres den eksisterende linje', async () => {
    const a = [svarStart, kald('c1', R(1), { status: 'done', roundComplete: true }), tænk(R(2))]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    const foerste = sene(container)[0]!
    expect(sene(container)).toHaveLength(1)
    const b = [...a, kald('c2', R(2), { status: 'running' })]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser side-opgaven" workingStepRunde={R(2)} />)
    expect(sene(container)).toHaveLength(1)
    expect(sene(container)[0]).toBe(foerste)
    const naeste = sene(container)[0]!
    expect(naeste).toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(naeste.textContent).toContain('Læser side-opgaven'))
  })
  it('tekst imellem lukker strækningen: den forrige linje står efterladt og en ny begynder', async () => {
    const a = [svarStart, kald('c1', R(1), { status: 'done', roundComplete: true }), tekst(R(2), 'Syntese'), kald('c2', R(2), { status: 'running' })]
    const { container } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming workingStep="Kører bash 2" workingStepRunde={R(2)} />)
    expect(sene(container)).toHaveLength(2)
    expect(sene(container)[1]).toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(sene(container)[1]!.textContent).toContain('Kører bash 2'))
  })
})

describe('strækning: runder uden tekst imellem er én linje (2/12-2026, tur 331191)', () => {
  const fær = (id: string, n: number) => kald(id, R(n), { status: 'done', roundComplete: true })
  it('tre tekstløse runder er én aktiv linje der står på seneste step; teksten lukker den, og næste runde får en ny linje', async () => {
    const første = [tekst(R(0), 'Stien var forkert'), kald('ls', R(0), { status: 'running' })]
    const { container, rerender } = render(<FoldScenarie blocks={første} runtimeBlokke={første} streaming workingStep="Kører ls scripts" workingStepRunde={R(0)} />)
    const linjer = () => Array.from(container.querySelectorAll('.rv-arbejdsrunde'))
    expect(linjer()).toHaveLength(1)
    const node = linjer()[0]!
    await waitFor(() => expect(node.textContent).toContain('Kører ls scripts'))
    // alle kald færdige og modellen tænker (runde 2): steppet STÅR, ingen «Tænker»
    const stræk = [tekst(R(0), 'Stien var forkert'), fær('ls', 0), tænk(R(1), 1), fær('commit', 1), tænk(R(2), 1), fær('log', 2), tænk(R(3))]
    rerender(<FoldScenarie blocks={stræk} runtimeBlokke={stræk} streaming />)
    expect(linjer()).toHaveLength(1)
    expect(linjer()[0]).toBe(node)
    expect(node).toHaveAttribute('data-aktiv-runde')
    expect(node.textContent).toContain('Kører ls scripts')
    expect(node.textContent).not.toContain('Tænker')
    // runde 2's kald er i gang: samme node, steppet skifter til det nye
    const midt = [tekst(R(0), 'Stien var forkert'), fær('ls', 0), tænk(R(1), 1), fær('commit', 1), tænk(R(2), 1), kald('log', R(2), { status: 'running' })]
    rerender(<FoldScenarie blocks={midt} runtimeBlokke={midt} streaming workingStep="Kører git log" workingStepRunde={R(2)} />)
    expect(linjer()).toHaveLength(1)
    expect(linjer()[0]).toBe(node)
    await waitFor(() => expect(node.textContent).toContain('Kører git log'))
    // runde 3's tekst begynder: linjen overdrager, og runde 3's tænkning ligger ikke i den
    const syn = [...stræk, tekst(R(3), 'Commiten ligger lokalt')]
    rerender(<FoldScenarie blocks={syn} runtimeBlokke={syn} streaming />)
    await waitFor(() => expect(node).toHaveAttribute('data-round-state', 'settled'))
    expect(linjer()).toHaveLength(1)                                   // ingen pladsholder før næste kald
    // runde 3's kald: en NY linje efter teksten, den forrige står efterladt
    const push = [...syn, kald('push', R(3), { status: 'running' })]
    rerender(<FoldScenarie blocks={push} runtimeBlokke={push} streaming workingStep="Kører git push" workingStepRunde={R(3)} />)
    expect(linjer()).toHaveLength(2)
    expect(linjer()[0]).toBe(node)
    expect(node).not.toHaveAttribute('data-aktiv-runde')
    expect(linjer()[1]).toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(linjer()[1]!.textContent).toContain('Kører git push'))
  })
})

describe('den aktive linje: kun working steps, det seneste står fast (2/12-2026)', () => {
  const fær = (id: string, n: number) => kald(id, R(n), { status: 'done', roundComplete: true })
  const linjer = (c: HTMLElement) => Array.from(c.querySelectorAll('.rv-arbejdsrunde'))
  it('et nyt step afløser det forrige; mellem to steps (modellen tænker) står det seneste', async () => {
    const a = [kald('a', R(0), { status: 'running' })]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming workingStep="Læser filen" workingStepRunde={R(0)} />)
    const node = linjer(container)[0]!
    await waitFor(() => expect(node.textContent).toContain('Læser filen'))
    const b = [fær('a', 0), tænk(R(1))]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser filen" workingStepRunde={R(0)} />)
    expect(node.textContent).toContain('Læser filen')
    expect(node.textContent).not.toContain('Tænker')
    const c = [...b, kald('b', R(1), { status: 'running' })]
    rerender(<FoldScenarie blocks={c} runtimeBlokke={c} streaming workingStep="Kører testene" workingStepRunde={R(1)} />)
    await waitFor(() => expect(node.textContent).toContain('Kører testene'))
    expect(node.textContent).not.toContain('Læser filen')
    // modellen tænker igen: «Kører testene» står
    const d = [fær('a', 0), tænk(R(1), 1), fær('b', 1), tænk(R(2))]
    rerender(<FoldScenarie blocks={d} runtimeBlokke={d} streaming workingStep="Kører testene" workingStepRunde={R(1)} />)
    expect(node.textContent).toContain('Kører testene')
    expect(node.textContent).not.toContain('Tænker')
  })
  it('har linjen aldrig haft en titel (turens første tænkning), står der «Tænker» indtil første step', async () => {
    const a = [tænk(R(0))]
    const { container, rerender } = render(<FoldScenarie blocks={a} runtimeBlokke={a} streaming />)
    await waitFor(() => expect(linjer(container)[0]!.textContent).toContain('Tænker'))
    const b = [tænk(R(0), 1), kald('a', R(0), { status: 'running' })]
    rerender(<FoldScenarie blocks={b} runtimeBlokke={b} streaming workingStep="Læser filen" workingStepRunde={R(0)} />)
    await waitFor(() => expect(linjer(container)[0]!.textContent).toContain('Læser filen'))
    expect(linjer(container)[0]!.textContent).not.toContain('Tænker')
  })
  it('titlen for en forladt strækning er modellens etiket for den SENESTE runde, ellers den foregående, ellers den mekaniske', () => {
    const b = [fær('a', 0), fær('b', 1), tekst(R(2), 'Syntese'), fær('c', 2)]
    const titel = (etiketter: Record<string, string>) => {
      const { container } = render(<FoldScenarie blocks={b} runtimeBlokke={b} streaming rundeEtiketter={etiketter} />)
      return container.querySelector('.rv-arbejdsrunde')?.textContent ?? ''
    }
    expect(titel({ a: 'Fandt fejlen', b: 'Rettede fejlen' })).toContain('Rettede fejlen')
    expect(titel({ a: 'Fandt fejlen' })).toContain('Fandt fejlen')
    expect(titel({})).not.toContain('Fandt')
  })
})
