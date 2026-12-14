import { describe, expect, it } from 'vitest'
import { opdel } from './raekkeModel'
import type { ContentBlock } from './sseProtocol'

/**
 * PERSISTENT LEVERANCEIDENTITET (MN-EIU, målt 8/12-2026).
 *
 * Kravet fra spec'ens acceptkriterier: «Placement and delivery phase survive
 * persistence and replay: a reloaded turn shows the surface where it was
 * originally placed and with the phase it was delivered in.»
 *
 * Fejlen testene her vogter: svar-sektionens nøgle faldt tilbage på en
 * POSITIONSTÆLLER (`svar:0`, `svar:1`) når blokken ikke havde `blokId` — og
 * medieblokke bærer den aldrig, fordi reduceren kun stempler tekst og
 * tænkning. En sen runde der blev indskudt før svaret skubbede tælleren, React
 * remountede fladen, og en åben widget eller et billede blinkede.
 *
 * Testen kører gennem `opdel` — den faktiske produktionsvej — ikke gennem en
 * kopi af reglen. Bemærk semantikken: sammenhængende ikke-arbejdsblokke udgør
 * ÉN sektion, og dens nøgle er ANKERET — den første stabile reference. (Den sammenkædede alle
 * referencer indtil 10/12-2026; så ændrede nøglen sig i det øjeblik et medie eller en sen
 * syntese blev tilføjet til sektionen, og svarteksten blev remountet midt i læsningen.)
 */

const tekst = (t: string, ekstra: Partial<Extract<ContentBlock, { type: 'text' }>> = {}): ContentBlock =>
  ({ type: 'text', text: t, ...ekstra })

const billede = (id: string): ContentBlock =>
  ({ type: 'image', attachment_id: id, filename: `${id}.png`, mime_type: 'image/png' })

const fil = (navn: string): ContentBlock =>
  ({ type: 'file', filename: navn, url: `https://api.srvlab.dk/files/${navn}` })

const kald = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'bash', input: {} })

const noegler = (blokke: readonly ContentBlock[]): string[] =>
  opdel(blokke, false, true).svarSektioner.flatMap((s) => (s.slags === 'blokke' ? [s.noegle] : []))

const indeholder = (n: string[], ref: string): boolean => n.some((k) => k.includes(ref))

describe('leverance-identitet gennem replay', () => {
  it('ankres i mediet når teksten ingen blokId har (persisteret), i teksten når den har (live)', () => {
    const persisteret = noegler([tekst('Her er resultatet.', { delivery: 'terminal' }), billede('att-1')])
    const live = noegler([tekst('Her er resultatet.', { delivery: 'terminal', blokId: 'run:0' }), billede('att-1')])
    expect(indeholder(persisteret, 'image:att-1')).toBe(true)
    expect(live).toEqual(['svar:run:0'])
  })

  it('et medie der tilføjes EFTER svarteksten ændrer ikke sektionens nøgle', () => {
    const tekstLive = tekst('Her er resultatet.', { delivery: 'terminal', blokId: 'run:0' })
    expect(noegler([tekstLive, billede('att-1')])).toEqual(noegler([tekstLive]))
    const video: ContentBlock = { type: 'video', attachment_id: 'vid-1', filename: 'k.mp4' }
    expect(noegler([tekstLive, billede('att-1'), video])).toEqual(noegler([tekstLive]))
  })

  it('flytter IKKE nøglen når en sen runde indskydes før svaret', () => {
    const foer = noegler([tekst('Svar.', { delivery: 'terminal' }), billede('att-1')])
    const efter = noegler([
      tekst('En mellemsyntese.', { roundKey: 'run:0' }),
      kald('t-1'),
      tekst('Svar.', { delivery: 'terminal' }),
      billede('att-1'),
    ])
    const billedeFoer = foer.find((n) => n.includes('image:att-1'))
    const billedeEfter = efter.find((n) => n.includes('image:att-1'))
    expect(billedeFoer).toBeDefined()
    // Det er hele pointen: samme flade, samme nøgle — ingen remount.
    expect(billedeEfter).toBe(billedeFoer)
  })

  it('giver to adskilte medie-sektioner hver sin nøgle', () => {
    // Et værktøjskald mellem dem splitter sektionerne.
    const n = noegler([
      tekst('Svar.', { delivery: 'terminal' }),
      fil('a.pdf'),
      kald('t-1'),
      fil('b.pdf'),
    ])
    const filNoegler = n.filter((x) => x.includes('file:'))
    expect(filNoegler.length).toBeGreaterThanOrEqual(2)
    expect(new Set(filNoegler).size).toBe(filNoegler.length)
  })

  it('falder stadig tilbage på positionsnøglen for tekst uden reference', () => {
    // Bagudkompatibilitet: en nøgle der allerede er vist må ikke skifte
    // betydning for ture uden medier.
    expect(noegler([tekst('Kun tekst.', { delivery: 'terminal' })])).toEqual(['svar:0'])
  })

  it('giver en udgivet fil en nøgle på dens url', () => {
    const n = noegler([tekst('Rapporten.', { delivery: 'terminal' }), fil('rapport.pdf')])
    expect(indeholder(n, 'file:https://api.srvlab.dk/files/rapport.pdf')).toBe(true)
  })

  it('skelner billede og video som anker (persisteret tekst uden blokId)', () => {
    const video: ContentBlock = { type: 'video', attachment_id: 'vid-1', filename: 'k.mp4' }
    const medBillede = noegler([tekst('Medier.', { delivery: 'terminal' }), billede('att-1'), video])
    const medVideo = noegler([tekst('Medier.', { delivery: 'terminal' }), video])
    expect(indeholder(medBillede, 'image:att-1')).toBe(true)
    expect(indeholder(medVideo, 'video:vid-1')).toBe(true)
    expect(medBillede).not.toEqual(medVideo)
  })

  it('er deterministisk — samme svar giver samme nøgler ved replay', () => {
    const blokke = [tekst('Svar.', { delivery: 'terminal' }), billede('att-1')]
    expect(noegler(blokke)).toEqual(noegler(blokke))
  })
})
