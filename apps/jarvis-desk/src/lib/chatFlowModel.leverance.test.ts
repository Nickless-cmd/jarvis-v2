/**
 * Placeringen er forfatterens valg — ikke en klient-regel.
 *
 * Bjørn 9/12-2026 ophævede bund-reglen fra 27/10: «Der er forskel på, hvornår
 * en præsentation bliver genereret, og hvor du vælger at placere den i
 * slutsvaret.» Serveren monterer fladen dér hvor markøren `⟦flade:<id>⟧` står
 * (`_monter_paa_plads` i `core/services/visible_runs_outcomes.py`).
 *
 * Derfor måler disse tests det MODSATTE af før: klienten må ikke omordne
 * noget. Kommer rækkefølgen forkert herfra, er det serveren der er forkert —
 * og det skal ses i serverens test, ikke kompenseres i visningen.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow, type ChatFlowInput } from './chatFlowModel'
import type { ContentBlock } from './sseProtocol'

const base: ChatFlowInput = {
  blocks: [],
  workingStep: null,
  rundeEtiketter: {},
  tankeResumeer: {},
  finalAnswerStarted: true,
  status: 'done',
}

/** Widget: `type: 'file'`, `text/html`, dannet af Jarvis selv. */
const widget: ContentBlock = {
  type: 'file',
  filename: 'flade.html',
  mime_type: 'text/html; charset=utf-8',
  kilde: 'generated',
  attachment_id: 'att-widget',
}

/** En udgivet HTML-fil er IKKE en widget — den skal ikke rammes. */
const udgivetHtml: ContentBlock = {
  type: 'file',
  filename: 'rapport.html',
  mime_type: 'text/html',
  kilde: 'published',
  attachment_id: 'att-pub',
}

const svar: ContentBlock = { type: 'text', text: 'Her er svaret.', phase: 'final_answer' }

function typer(blocks: ContentBlock[]): string[] {
  return blocks.map((block) => (block.type === 'file' ? `file:${block.filename}` : block.type))
}

describe('deriveChatFlow — klienten flytter intet', () => {
  it('lader widgetten stå FOER teksten naar serveren gav den det indeks', () => {
    const model = deriveChatFlow({ ...base, blocks: [widget, svar] })
    expect(typer(model.finalBlocks)).toEqual(['file:flade.html', 'text'])
  })

  it('lader widgetten stå EFTER teksten naar serveren gav den det indeks', () => {
    const model = deriveChatFlow({ ...base, blocks: [svar, widget] })
    expect(typer(model.finalBlocks)).toEqual(['text', 'file:flade.html'])
  })

  it('bevarer en komposition med tre flader paa tre pladser', () => {
    // Præcis den struktur Bjørn bad om: indledning, flade, forklaring, flade,
    // konklusion, flade. Serveren har allerede splittet tekstblokkene.
    const anden: ContentBlock = { ...widget, filename: 'flade2.html', attachment_id: 'att-2' }
    const tredje: ContentBlock = { ...widget, filename: 'flade3.html', attachment_id: 'att-3' }
    const model = deriveChatFlow({
      ...base,
      blocks: [
        { type: 'text', text: 'Indledning.', phase: 'final_answer' },
        widget,
        { type: 'text', text: 'Forklaring.', phase: 'final_answer' },
        anden,
        { type: 'text', text: 'Konklusion.', phase: 'final_answer' },
        tredje,
      ],
    })
    expect(typer(model.finalBlocks)).toEqual([
      'text',
      'file:flade.html',
      'text',
      'file:flade2.html',
      'text',
      'file:flade3.html',
    ])
  })

  it('lader image og video blive ved deres vaerktoej', () => {
    const billede: ContentBlock = {
      type: 'image',
      src: 'https://x/y.png',
      alt: 'billede',
      attachment_id: 'att-img',
    }
    const model = deriveChatFlow({ ...base, blocks: [billede, svar] })
    expect(typer(model.finalBlocks)).toEqual(['image', 'text'])
  })

  it('rammer IKKE en udgivet html-fil', () => {
    const model = deriveChatFlow({ ...base, blocks: [udgivetHtml, svar] })
    expect(typer(model.finalBlocks)).toEqual(['file:rapport.html', 'text'])
  })

  it('bevarer raekkefoelgen mellem flere leverancer', () => {
    const anden: ContentBlock = { ...widget, filename: 'flade2.html', attachment_id: 'att-2' }
    const model = deriveChatFlow({ ...base, blocks: [widget, anden, svar] })
    expect(typer(model.finalBlocks)).toEqual([
      'file:flade.html',
      'file:flade2.html',
      'text',
    ])
  })
})
