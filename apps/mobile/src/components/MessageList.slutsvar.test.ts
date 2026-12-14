/**
 * Mobilen: en flade er en LEVERANCE, ikke arbejde (Bjørn 8/12-2026).
 *
 * Desk har haft en gate hele tiden; mobilen havde ingen. `buildStreamingRows`
 * skubbede enhver `file`-blok ind som en `attachments`-række i den levende
 * strøm — også en genereret `text/html`, som dermed blev tegnet MIDT i
 * arbejdsrunden på telefonen men i bunden på desk. Samme tur, to semantikker.
 *
 * Gaten er `finalAnswerStarted`, som kommer fra serverens `final_answer_start`
 * og kun udsendes fra et runtime-løfte. Uden den bygges ingen række.
 */
import { buildStreamingRows } from './MessageList'
import type { ContentBlock } from '../lib/sseProtocol'

const LANG =
  'Dette er et langt svar som serveren leverede i et enkelt hug, og det maa ikke vises paa en gang.'

const widget: ContentBlock = {
  type: 'file',
  filename: 'flade.html',
  mime_type: 'text/html; charset=utf-8',
  kilde: 'generated',
  attachment_id: 'att-widget',
} as ContentBlock

/** En UDGIVET fil — ikke en flade. Den skal vises straks, som før. */
const udgivet: ContentBlock = {
  type: 'file',
  filename: 'rapport.pdf',
  mime_type: 'application/pdf',
  kilde: 'published',
  attachment_id: 'att-fil',
} as ContentBlock

const tekst: ContentBlock = { type: 'text', text: LANG, phase: 'final_answer' } as ContentBlock

/** Antal attachments-rækker i strømmen. */
function vedhaeftningsRækker(rows: ReturnType<typeof buildStreamingRows>): number {
  return rows.filter((r) => r.kind === 'attachments').length
}

describe('buildStreamingRows — fladen holdes tilbage til slutsvaret', () => {
  it('bygger INGEN række for en widget mens arbejdet kører', () => {
    const rows = buildStreamingRows([tekst, widget], true, false)
    expect(vedhaeftningsRækker(rows)).toBe(0)
  })

  it('bygger rækken i det øjeblik fasen er erklæret', () => {
    const rows = buildStreamingRows([tekst, widget], true, true)
    expect(vedhaeftningsRækker(rows)).toBe(1)
  })

  it('viser en UDGIVET fil straks — den er et resultat, ikke en leverance', () => {
    const rows = buildStreamingRows([tekst, udgivet], true, false)
    expect(vedhaeftningsRækker(rows)).toBe(1)
  })

  it('en widget uden attachment_id er ikke en flade og maa ikke skjules', () => {
    // `erWidget` kræver en registreret vedhæftning. Uden den kan fladen ikke
    // hente sit dokument, og saa er blokken et almindeligt fil-kort.
    const udenId = { ...widget, attachment_id: undefined } as ContentBlock
    const rows = buildStreamingRows([tekst, udenId], true, false)
    expect(vedhaeftningsRækker(rows)).toBe(1)
  })
})
