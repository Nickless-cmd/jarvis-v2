import { describe, it, expect, beforeEach } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import { MarkdownRenderer } from './MarkdownRenderer'
import { nulstilFladeLog, saetFladeLogSender, MAKS_PR_SESSION, type FladeObservation } from '../../lib/fladeLog'

// Side-opgave side-155f2dc398: klientlog ved renderbeslutningen.
//
// Kravet var eksplicit: testen skal fyre på en tekst der IKKE bliver en flade
// — den fejlform der ellers er usynlig. En test der kun dækker den korrekte
// vej ville bevise at loggen kan tie, ikke at den kan sige noget.
const SPEC = '{"type":"comparison","title":"Test","columns":["A","B"],"rows":[{"label":"x","values":["1","2"]}]}'
const KORREKT = `Her er fladen:\n\n\`\`\`jarvis-ui\n${SPEC}\n\`\`\`\n\nEfter.`
const MAST = `Her er fladen:\n\n\`\`\`jarvis-ui ${SPEC}\n\`\`\`\n\nEfter.`
// Hegnet står midt i en linje, så det aldrig bliver et <pre>.
const UDEN_FENCE = `Her er fladen: \`\`\`jarvis-ui ${SPEC} \`\`\` — midt i linjen.`
const PROSA = 'Ahh — *fladen*, ikke falden 😄 Jeg skrev `jarvis-ui` som ord.'

let fanget: FladeObservation[] = []

beforeEach(() => {
  cleanup()
  nulstilFladeLog()
  fanget = []
  saetFladeLogSender((s) => fanget.push(s))
})

const udfald = () => fanget.map((s) => s.udfald)

describe('klientlog ved renderbeslutningen', () => {
  it('gengiver en flade efter en umatchet inline-backtick og et afsnitsskift', () => {
    const text = `Umatchet \` kode.\n\n\`\`\`jarvis-ui\n${SPEC}\n\`\`\``
    const { container } = render(<MarkdownRenderer text={text} streaming={false} />)
    expect(container.textContent).toContain('Umatchet ` kode.')
    expect(container.querySelector('.native-rich')).not.toBeNull()
  })
  it('lader et hegn på en ny linje afbryde et umatchet inline-span', () => {
    const text = `Eksempel: \`\`\`\`\n\`\`\`jarvis-ui\n${SPEC}\n\`\`\` \`\`\`\` her.`
    const { container } = render(<MarkdownRenderer text={text} streaming={false} />)
    expect(container.querySelector('.native-rich')).not.toBeNull()
  })
  it('gengiver et indrykket eksempel som kode', () => {
    const text = `Umatchet \` kode.\n\n    \`\`\`jarvis-ui\n    ${SPEC}\n    \`\`\``
    const { container } = render(<MarkdownRenderer text={text} streaming={false} />)
    expect(container.querySelector('.native-rich')).toBeNull()
    expect(fanget).toEqual([])
  })
  it('logger ikke indrykket kode under streaming eller ved finalize', () => {
    const text = `    \`\`\`jarvis-ui\n    ${SPEC}\n    \`\`\``
    const { rerender } = render(<MarkdownRenderer text="" streaming />)
    for (let i = 1; i <= text.length; i++) rerender(<MarkdownRenderer text={text.slice(0, i)} streaming />)
    rerender(<MarkdownRenderer text={text} streaming={false} />)
    expect(fanget).toEqual([])
  })
  it.each(['~~~', '````'])('bevarer %s-kodeeksempel uden flade eller falsk diagnostik', (marker) => {
    const example = `${marker}markdown\n\`\`\`jarvis-ui {"type":"stats"}\n\`\`\`\n${marker}`
    const { container } = render(<MarkdownRenderer text={example} streaming={false} />)
    expect(container.querySelector('.native-rich')).toBeNull()
    expect(container.querySelector('pre')?.textContent).toBe('```jarvis-ui {"type":"stats"}\n```\n')
    expect(fanget).toEqual([])
  })

  it('logger ikke wrong-lang for et andet kodesprog der nævner jarvis-ui', () => {
    const example = '```text-jarvis-ui\nconst x = 1\n```'
    const { container } = render(<MarkdownRenderer text={example} streaming={false} />)
    expect(container.querySelector('pre')?.textContent).toBe('const x = 1\n')
    expect(udfald()).not.toContain('wrong-lang')
  })

  it('gengiver et indlejret jarvis-ui-hegn i et inline-kodespan som kode', () => {
    const example = 'Eksempel: ```` ```jarvis-ui\n{"type":"stats"}\n``` ```` her.'
    const { container } = render(<MarkdownRenderer text={example} streaming={false} />)
    expect(container.querySelector('.native-rich')).toBeNull()
    expect(container.querySelector('code')?.textContent).toContain('```jarvis-ui')
    expect(fanget).toEqual([])
  })

  it('logger ikke et inline-kodeeksempel under gradvis streaming', () => {
    const example = 'Eksempel: ```` ```jarvis-ui\n{"type":"stats"}\n``` ```` her.'
    const { container, rerender } = render(<MarkdownRenderer text="" streaming />)
    for (let i = 1; i <= example.length; i++) rerender(<MarkdownRenderer text={example.slice(0, i)} streaming />)
    rerender(<MarkdownRenderer text={example} streaming={false} />)
    expect(container.querySelector('.native-rich')).toBeNull()
    expect(container.querySelector('code')?.textContent).toContain('```jarvis-ui')
    expect(fanget).toEqual([])
  })

  it.each(['~~~', '````'])('bevarer %s-kodeeksempel under gradvis streaming', (marker) => {
    const example = `${marker}markdown\n\`\`\`jarvis-ui {"type":"stats"}\n\`\`\`\n${marker}`
    const { container, rerender } = render(<MarkdownRenderer text="" streaming />)
    for (let i = 1; i <= example.length; i++) rerender(<MarkdownRenderer text={example.slice(0, i)} streaming />)
    rerender(<MarkdownRenderer text={example} streaming={false} />)
    expect(container.querySelector('.native-rich')).toBeNull()
    expect(container.querySelector('pre')?.textContent).toBe('```jarvis-ui {"type":"stats"}\n```\n')
    expect(fanget).toEqual([])
  })
  it('logger native når blokken FAKTISK bliver en flade', () => {
    render(<MarkdownRenderer text={KORREKT} streaming={false} />)
    expect(udfald()).toContain('native')
  })

  it('den maste form når ikke længere loggen — den reddes før render', () => {
    // HISTORIK (25/10-2026): denne test hed før «logger wrong-lang for den
    // maste form» og krævede at fejlformen blev LOGGET. Loggen var det eneste
    // spor, fordi kodeblokken blev tom og hverken teksten eller DB'en viste
    // hvorfor.
    //
    // Nu reddes formen i `enforceStructure.unfoldJarvisUiFence`, FØR
    // `pre`-grenen ser den. Så der er intet at logge — og det er pointen:
    // en log der stadig fyrer her ville betyde at reparationen ikke virkede.
    //
    // Kravet er bevaret i skarpere form: formen må hverken give en tom
    // kodeblok eller et `wrong-lang`-snapshot.
    render(<MarkdownRenderer text={MAST} streaming={false} />)
    expect(udfald()).not.toContain('wrong-lang')
  })

  it('logger no-pre-node når blokken aldrig bliver et <pre>', () => {
    // `pre`-grenen ser denne slet ikke. Det er derfor loggen har to steder.
    render(<MarkdownRenderer text={UDEN_FENCE} streaming={false} />)
    expect(udfald()).toContain('no-pre-node')
  })

  it('logger IKKE no-pre-node for en prosa-omtale uden hegn', () => {
    render(<MarkdownRenderer text={PROSA} streaming={false} />)
    expect(fanget).toEqual([])
  })

  it('logger ikke wrong-lang mens et jarvis-ui-hegn er åbent', () => {
    const aaben = `Her:\n\n\`\`\`jarvis-ui {"type":"comparison"`
    render(<MarkdownRenderer text={aaben} streaming />)
    expect(udfald()).not.toContain('wrong-lang')
  })

  it('samme blok med voksende længde giver præcis ÉN log-linje', () => {
    const { rerender } = render(<MarkdownRenderer text="" streaming={false} />)
    for (let n = 0; n < 20; n++) {
      rerender(<MarkdownRenderer text={`${UDEN_FENCE}${' x'.repeat(n)}`} streaming={false} />)
    }
    expect(udfald()).toEqual(['no-pre-node'])
  })

  it('begrænser antallet af snapshots gennem en hel stream', () => {
    // Streaming kalder rendereren én gang pr. delta. Målt 25/10-2026 er
    // nøglen `udfald + lang + blokkens første 80 tegn`, så hver NY blokform
    // er en ny observation — det er information, ikke støj. Men antallet skal
    // være en brøkdel af deltaerne, ellers bliver loggen selv problemet.
    //
    // Jeg krævede først præcis ÉT snapshot. Det var forkert: blokken vokser
    // gennem streamen, så der ER flere former. Kravet skal være en grænse,
    // ikke et fast tal — ellers måler testen noget andet end den påstår.
    const { rerender } = render(<MarkdownRenderer text="" streaming />)
    for (let n = 1; n <= MAST.length; n++) {
      rerender(<MarkdownRenderer text={MAST.slice(0, n)} streaming />)
    }
    const antal = fanget.length
    expect(antal).toBeGreaterThan(0)
    expect(antal).toBeLessThan(MAST.length / 10)
  })

  it('holder sig under loftet pr. sidevisning', () => {
    for (let i = 0; i < MAKS_PR_SESSION + 10; i++) {
      const tekst = `x \`\`\`jarvis-ui variant ${i}\`\`\``
      render(<MarkdownRenderer text={tekst} streaming={false} />)
      cleanup()
    }
    expect(fanget.length).toBeLessThanOrEqual(MAKS_PR_SESSION)
  })
})
