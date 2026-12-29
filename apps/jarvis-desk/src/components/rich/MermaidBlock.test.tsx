import { describe, it, expect, vi, beforeEach } from 'vitest'
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react'

// Mermaid er ~4 MB og rører DOM'en. Vi måler KALDENE, ikke biblioteket.
const renderMock = vi.fn()
const initializeMock = vi.fn()

vi.mock('mermaid', () => ({
  default: {
    initialize: (...a: unknown[]) => initializeMock(...a),
    render: (...a: unknown[]) => renderMock(...a),
  },
}))

// Shiki er tungt og ligegyldigt her — vi skal kun se HVILKEN blok der valgtes.
vi.mock('./CodeBlock', () => ({
  CodeBlock: ({ code, lang }: { code: string; lang: string }) => (
    <pre data-testid="kodeblok" data-lang={lang}>{code}</pre>
  ),
}))

import { MarkdownRenderer } from './MarkdownRenderer'

const diagram = (navn: string) => `\`\`\`mermaid\nflowchart TD\n  ${navn} --> B\n\`\`\``

describe('mermaid i chatview', () => {
  beforeEach(() => {
    renderMock.mockReset()
    cleanup()
  })

  it('er koblet på: en mermaid-fence bliver til et diagram, ikke en kodeblok', () => {
    const { container } = render(<MarkdownRenderer text={diagram('KOBLING')} streaming />)
    expect(container.querySelector('.mermaid-pending')).not.toBeNull()
    expect(container.querySelector('[data-testid="kodeblok"]')).toBeNull()
  })

  it('tegner IKKE mens blokken stadig streamer', async () => {
    renderMock.mockResolvedValue({ svg: '<svg id="VENTER" />' })
    const { container } = render(<MarkdownRenderer text={diagram('VENTER')} streaming />)
    // En uafsluttet fence kan ikke parses. Et forsøg ville skifte blokken fra
    // kode til diagram midt i turen — præcis den formændring vi undgår.
    //
    // VI SKAL VENTE: mermaid-kaldet sker i en mikrotask bag `import()`. En
    // synkron kontrol ville passere uanset hvad og måle ingenting — den fejl
    // blev målt 6/10, hvor mutationen «streaming={false}» gik igennem.
    await new Promise((r) => setTimeout(r, 0))
    expect(renderMock).not.toHaveBeenCalled()
    expect(container.querySelector('.mermaid-pending')).not.toBeNull()
  })

  it('tegner diagrammet når blokken er færdig', async () => {
    renderMock.mockResolvedValue({ svg: '<svg id="FAERDIG"><rect /></svg>' })
    const { container } = render(<MarkdownRenderer text={diagram('FAERDIG')} streaming={false} />)
    await waitFor(() => expect(container.querySelector('.mermaid-block svg')).not.toBeNull())
    expect(renderMock).toHaveBeenCalledTimes(1)
  })

  it('tegner et FROSSET diagram mens den levende hale stadig streamer', async () => {
    // Kun den sidste blok er levende (samme antagelse delIBlokke bygger på).
    // Derfor må et diagram i en færdig blok tegnes straks — ikke vente på
    // hele svaret.
    renderMock.mockResolvedValue({ svg: '<svg id="FROSSET" />' })
    const tekst = `${diagram('FROSSET')}\n\nResten skrives stadig`
    const { container } = render(<MarkdownRenderer text={tekst} streaming />)
    await waitFor(() => expect(container.querySelector('.mermaid-block svg')).not.toBeNull())
  })

  it('holder en mermaid-fence SAMLET gennem blokdelingen', async () => {
    renderMock.mockResolvedValue({ svg: '<svg id="SAMLET" />' })
    const tekst = `Før.\n\n${diagram('SAMLET')}\n\nEfter.`
    const { container } = render(<MarkdownRenderer text={tekst} streaming />)
    // Ét diagram, ingen kodeblok: var fencen splittet, ville halen stå som kode.
    // Blokken er frossen (den er ikke halen), så den tegner straks — vi venter
    // på at tegningen lander i stedet for at måle midt i en state-update.
    await waitFor(() => expect(container.querySelectorAll('.mermaid-block')).toHaveLength(1))
    expect(container.querySelectorAll('[data-testid="kodeblok"]')).toHaveLength(0)
    expect(container.textContent).toContain('Efter.')
  })

  it('falder tilbage til en kodeblok når kilden ikke kan parses', async () => {
    renderMock.mockRejectedValue(new Error('parse-fejl'))
    const { container } = render(
      <MarkdownRenderer text={'```mermaid\nikke gyldig mermaid\n```'} streaming={false} />,
    )
    // Et dårligt diagram bliver kode — ikke en tom rude.
    await waitFor(() => expect(container.querySelector('[data-testid="kodeblok"]')).not.toBeNull())
    expect(container.querySelector('[data-testid="kodeblok"]')?.getAttribute('data-lang')).toBe('mermaid')
  })

  it('tegner kun ÉN gang for samme kilde', async () => {
    renderMock.mockResolvedValue({ svg: '<svg id="CACHE" />' })
    const kode = diagram('CACHE')
    const a = render(<MarkdownRenderer text={kode} streaming={false} />)
    await waitFor(() => expect(a.container.querySelector('svg')).not.toBeNull())
    a.unmount()
    const b = render(<MarkdownRenderer text={kode} streaming={false} />)
    // Modul-cachen: remount tegner ikke forfra (ingen flicker i StrictMode).
    expect(b.container.querySelector('svg')).not.toBeNull()
    expect(renderMock).toHaveBeenCalledTimes(1)
  })

  it('saniterer diagram-outputtet', async () => {
    renderMock.mockResolvedValue({ svg: '<svg id="SEC" />' })
    render(<MarkdownRenderer text={diagram('SEC')} streaming={false} />)
    // Mermaid initialiseres ÉN gang for hele modulet (løftet caches), så
    // kaldet kan stamme fra en tidligere test i denne fil. Vi kræver derfor
    // at HVERT kald satte strict — ikke at netop dette gjorde.
    await waitFor(() => expect(initializeMock.mock.calls.length).toBeGreaterThan(0))
    for (const [arg] of initializeMock.mock.calls) {
      // SVG'en indsættes med dangerouslySetInnerHTML — strict er værn mod
      // fjendtlige labels i diagram-kilden.
      expect((arg as Record<string, unknown>).securityLevel).toBe('strict')
    }
  })
})

// ── Animations-stripningen må ikke ramme hele appen ──────────────────────────
//
// 0.6.202 gik ud med `* { animation: none !important }` indsat i diagrammets
// `<style>`. En `<style>` inde i et INLINE svg er ikke scopet til svg'en — den
// er et dokument-niveau stylesheet som alle andre, så reglen slog hver
// animation og transition i HELE desk ud. Bjørn så det straks: «desk
// animationer er stuck dem alle sammen på det nye build».
//
// Fejlen var usynlig for de otte eksisterende tests, fordi ingen af dem
// renderer et diagram OG måler en animation i samme dokument. Testen her måler
// i stedet TEKSTEN: reglen skal bære diagrammets eget id.

describe('animations-stripningen', () => {
  it('reglen er scopet til diagrammets eget id — aldrig et bart `*`', async () => {
    const { udenAnimationForTest } = await import('./MermaidBlock')
    const svg = '<svg id="mermaid-abc"><style>.edge{animation:flow 1s infinite}</style></svg>'
    const ud = udenAnimationForTest(svg, 'mermaid-abc')
    expect(ud).toContain('#mermaid-abc * { animation: none !important')
    // Et bart `* {` ville gælde hele dokumentet.
    expect(ud).not.toMatch(/<style[^>]*>\s*\*\s*\{/)
  })

  it('diagrammets egne animationer bliver stadig slået fra', async () => {
    const { udenAnimationForTest } = await import('./MermaidBlock')
    const ud = udenAnimationForTest('<svg id="m1"><style>x</style></svg>', 'm1')
    expect(ud).toContain('animation: none !important')
    expect(ud).toContain('transition: none !important')
  })
})

// ── Visningsrammen: bredde, klipping og zoom (10/12-2026) ────────────────────
//
// Bjørn: «det bliver klippet og bruger ikk hele breden på chatview og indholdet
// render udenfor visning framen og man kan ikk zoome ind eller ud».
//
// De tre fejl havde hver sin årsag, og de måles hver for sig her:
//   1. Mermaid sætter `style="max-width: <naturlig>px"` på sit eget SVG, og en
//      inline-stil slår stylesheet'et. Diagrammet stod fast på 323 px, uanset
//      hvor bred fladen var.
//   2. Rammen havde kun `overflow-x`, så et højt diagram løb ud af billedet.
//   3. Der fandtes ingen zoom-mekanisme overhovedet.
//
// jsdom har ingen layout-motor, så det der MÅLES er de stilarter komponenten
// sætter — ikke hvordan browseren tegner dem. Geometrien blev målt separat i
// Chromium på den byggede flade (390 px: 364 px af 388 px ramme, intet klippet).
describe('diagrammets visningsramme', () => {
  const tegnet = (id: string) => ({ svg: `<svg id="${id}" viewBox="0 0 400 800"><rect /></svg>` })

  /** SVG'en skal hentes PÅ NY ved hver måling. `dangerouslySetInnerHTML` betyder
   *  at React udskifter noden når indholdet lander, og en fastholdt reference
   *  peger derefter på et løsrevet træ — den måler den gamle tilstand.
   *  (Første udgave af disse tests gjorde netop det og meldte falsk fejl.) */
  const svgNu = (c: HTMLElement) => {
    const el = c.querySelector('.mermaid-viewport svg')
    expect(el).not.toBeNull()
    return el as SVGElement
  }
  const knapNu = (c: HTMLElement, i: number) =>
    c.querySelectorAll('.mermaid-zoom-bar button')[i] as HTMLButtonElement

  it('fylder fladen og løfter mermaid\'s eget bredde-loft', async () => {
    renderMock.mockResolvedValue(tegnet('BRED'))
    const { container } = render(<MarkdownRenderer text={diagram('BRED')} streaming={false} />)

    // width:100% + et loft på 2× den naturlige bredde. Loftet er der, fordi et
    // lille diagram ellers bliver blæst op til mange gange sin egen tekst.
    await waitFor(() => expect(svgNu(container).style.maxWidth).toBe('800px'))
    expect(svgNu(container).style.width).toBe('100%')
    expect(container.querySelector('.mermaid-zoom-bar')).not.toBeNull()
  })

  it('zoomer ind og ud omkring den naturlige bredde', async () => {
    renderMock.mockResolvedValue(tegnet('ZOOM'))
    const { container } = render(<MarkdownRenderer text={diagram('ZOOM')} streaming={false} />)
    await waitFor(() => expect(svgNu(container).style.maxWidth).toBe('800px'))
    expect(container.querySelectorAll('.mermaid-zoom-bar button')).toHaveLength(3)

    fireEvent.click(knapNu(container, 2)) // zoom ind
    await waitFor(() => expect(svgNu(container).style.width).toBe('500px'))
    // Loftet SKAL væk når læseren selv zoomer — ellers ville 2×-loftet
    // blokere for den eneste vej til at se detaljerne.
    expect(svgNu(container).style.maxWidth).toBe('none')
    expect(container.querySelector('.mermaid-zoom-niveau')?.textContent).toBe('125 %')

    fireEvent.click(knapNu(container, 0)) // zoom ud
    await waitFor(() => expect(svgNu(container).style.width).toBe('100%'))
    expect(container.querySelector('.mermaid-zoom-niveau')?.textContent).toBe('tilpas')
  })

  it('«tilpas» nulstiller efter man har zoomet', async () => {
    renderMock.mockResolvedValue(tegnet('NULSTIL'))
    const { container } = render(<MarkdownRenderer text={diagram('NULSTIL')} streaming={false} />)
    await waitFor(() => expect(svgNu(container).style.maxWidth).toBe('800px'))

    fireEvent.click(knapNu(container, 2))
    fireEvent.click(knapNu(container, 2))
    await waitFor(() => expect(svgNu(container).style.width).toBe('625px')) // 400 × 1,25²

    fireEvent.click(knapNu(container, 1)) // niveau-knappen = tilpas
    await waitFor(() => expect(svgNu(container).style.width).toBe('100%'))
    expect(svgNu(container).style.maxWidth).toBe('800px')
  })

  it('viser ingen zoom-linje mens diagrammet stadig venter', () => {
    const { container } = render(<MarkdownRenderer text={diagram('VENTER-ZOOM')} streaming />)
    expect(container.querySelector('.mermaid-pending')).not.toBeNull()
    // En zoom-knap over en tom ramme ville love noget der ikke findes endnu.
    expect(container.querySelector('.mermaid-zoom-bar')).toBeNull()
  })
})

// Gantt-kolonner (companion-paritet 27/12-2026). Samme eksempler som
// Python-testen for rens_gantt_kolonner: reglen findes to steder, fordi
// desk rendrer klient-side og mobilen server-side.
import { rensGanttKolonner } from './MermaidBlock'

describe('rensGanttKolonner', () => {
  it('renser kolon i gantt-titel', () => {
    const kilde = 'gantt\n  title Plan: Q1\n  Opgave :a1, 2026-01-01, 3d'
    expect(rensGanttKolonner(kilde)).toContain('title Plan： Q1')
  })

  it('renser sektion og opgavenavn, metadata-kolonnet står', () => {
    const kilde =
      'gantt\n  section Fase: 1\n  Review: kode :a1, 2026-01-01, 3d\n  Anden :after a1, 2d'
    const renset = rensGanttKolonner(kilde)
    expect(renset).toContain('section Fase： 1')
    expect(renset).toContain('Review： kode :a1, 2026-01-01, 3d')
    expect(renset).toContain('Anden :after a1, 2d')
  })

  it('lader gantt uden tekstkolonner og andre diagrammer urørt', () => {
    const gantt = 'gantt\n  dateFormat YYYY-MM-DD\n  Opgave :done, a1, 2026-01-01, 3d'
    expect(rensGanttKolonner(gantt)).toBe(gantt)
    const flow = 'flowchart TD\n  A[Plan: Q1] --> B[Tid: nu]'
    expect(rensGanttKolonner(flow)).toBe(flow)
  })

  // HH:mm-cases: samme eksempler som Python-testen
  // (tests/test_mermaid_render.py). Den gamle regel tog den SIDSTE kolon
  // som metadata-kolon; i `QA :t2, 10:00, 11:15` er det klokkeslætets
  // kolon, metadataen efter den (`15`) lignede ikke metadata, og ALLE
  // kolonner blev fuldbredde — også metadata-kolonnet selv. Et gyldigt
  // diagram blev ødelagt af rensningen selv.
  it('lader gyldig HH:mm-gantt helt urørt', () => {
    const kilde =
      'gantt\n  dateFormat HH:mm\n  axisFormat %H:%M\n' +
      '  Dev :t1, 09:00, 10:00\n' +
      '  QA :t2, 10:00, 11:15\n' +
      '  Efter :after t2, 1h'
    expect(rensGanttKolonner(kilde)).toBe(kilde)
  })

  it('renser tekst-kolon i navnet, men klokkeslæt og metadata står urørt', () => {
    const kilde = 'gantt\n  dateFormat HH:mm\n  QA: tjek :t2, 10:00, 11:15'
    expect(rensGanttKolonner(kilde)).toBe(
      'gantt\n  dateFormat HH:mm\n  QA： tjek :t2, 10:00, 11:15',
    )
    // Klokkeslæt i selve navnet: dets kolon er tekst og renses, mens
    // metadataens klokkeslæt står.
    const kilde2 = 'gantt\n  Moede 10:00 :t2, 11:00, 12:00'
    expect(rensGanttKolonner(kilde2)).toBe('gantt\n  Moede 10：00 :t2, 11:00, 12:00')
  })

  it('lader dato med klokkeslæt og status urørt', () => {
    const kilde =
      'gantt\n  dateFormat YYYY-MM-DD HH:mm\n' +
      '  QA :crit, t2, 2026-01-01 10:00, 2026-01-01 11:15\n' +
      '  Uden id :10:00, 11:15'
    expect(rensGanttKolonner(kilde)).toBe(kilde)
  })
})
