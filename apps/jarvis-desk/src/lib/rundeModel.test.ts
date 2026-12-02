import { describe, it, expect } from 'vitest'
import { efterfoelgerSynlig, rundeTilstande, samlRunder, tildelRunder } from './rundeModel'
import type { ContentBlock } from './sseProtocol'

const k = (key: string | undefined, over: Record<string, unknown> = {}) => (key ? { roundKey: key, ...over } : over)
const tænk = (key?: string, seconds?: number): ContentBlock => ({ type: 'thinking', thinking: 'x', ...(seconds != null ? { seconds } : {}), ...k(key) } as ContentBlock)
const tekst = (key?: string, extra: Record<string, unknown> = {}): ContentBlock => ({ type: 'text', text: 'syntese', phase: 'commentary', ...k(key), ...extra } as ContentBlock)
const kald = (id: string, key?: string, over: Record<string, unknown> = {}): ContentBlock => ({ type: 'tool_use', id, name: 'bash', input: {}, status: 'done', ...k(key), ...over } as ContentBlock)
const R = (n: number) => `run:round:${n}`

describe('autoritativ identitet', () => {
  it('thinking, narration og kald knyttes til deres faktiske runde fra ankomsten, uden retrospektiv ændring', () => {
    const forløb: ContentBlock[] = [tænk(R(0), 1), tekst(R(0)), kald('c0', R(0), { roundComplete: true }), tænk(R(1)), kald('c1', R(1)), kald('c2', R(1)), tænk(R(2))]
    const slut = tildelRunder(forløb).map((t) => t?.noegle)
    // Hvert præfiks af forløbet (som det ville se ud mens det ankommer) giver samme tildeling for de blokke der allerede fandtes.
    for (let n = 1; n <= forløb.length; n++) expect(tildelRunder(forløb.slice(0, n)).map((t) => t?.noegle)).toEqual(slut.slice(0, n))
    expect(slut).toEqual([R(0), R(0), R(0), R(1), R(1), R(1), R(2)])
  })

  it('flere kald i samme runde er én runde, selvstændige runder uden syntese imellem er to', () => {
    const r = rundeTilstande([kald('a', R(0)), kald('b', R(0)), kald('c', R(1))], false)
    expect(r.map((x) => [x.noegle, x.vaerktoejer])).toEqual([[R(0), ['a', 'b']], [R(1), ['c']]])
  })

  it('en runde uden værktøjskald har sin egen identitet og er mekanisk færdig', () => {
    const [r] = rundeTilstande([tænk(R(3), 2), tekst(R(3))], true)
    expect(r).toMatchObject({ noegle: R(3), kilde: 'autoritativ', vaerktoejer: [], mekaniskFaerdig: true, taenkerUnderVejs: false })
  })

  it('thinking er aktivitet fra ankomsten: åben tanke er «tænker under vejs» uden at et kald findes', () => {
    expect(rundeTilstande([tænk(R(1))], true)[0]).toMatchObject({ taenkerUnderVejs: true, vaerktoejer: [] })
    expect(rundeTilstande([tænk(R(1), 3)], true)[0]).toMatchObject({ taenkerUnderVejs: false })
  })

  it('round_complete er værktøjernes mekaniske afslutning og siger intet om tænkningen i runden', () => {
    const [r] = rundeTilstande([kald('c0', R(0), { roundComplete: true }), tænk(R(0))], true)
    expect(r).toMatchObject({ mekaniskFaerdig: true, taenkerUnderVejs: true })
  })

  it('den sidste runde kan slutte uden efterfølgende runde; afbrydelse markeres som afbrudt', () => {
    const afsluttet = rundeTilstande([kald('c0', R(0), { roundComplete: true }), tænk(R(1), 1)], false)
    expect(afsluttet.map((r) => r.afbrudt)).toEqual([false, false])
    const afbrudt = rundeTilstande([kald('c0', R(0), { status: 'running' }), tænk(R(1))], false)
    expect(afbrudt.map((r) => r.afbrudt)).toEqual([true, true])
  })

  it('tekst er arbejde, medmindre serveren klassificerer den som leverance', () => {
    const t = tildelRunder([tekst(undefined), tekst(R(0), { delivery: 'terminal' }), tekst(R(0), { code_answer_start: true })])
    expect(t.map((x) => x?.kilde ?? null)).toEqual(['udledt', null, null])
  })

  it('mekanisk færdig følger runtime (roundComplete), ikke status', () => {
    expect(rundeTilstande([kald('c0', R(0), { status: 'done' })], true)[0]!.mekaniskFaerdig).toBe(false)
    expect(rundeTilstande([kald('c0', R(0), { status: 'done', roundComplete: true })], true)[0]!.mekaniskFaerdig).toBe(true)
  })
})

describe('udledt identitet (historisk) er deterministisk og adskilt', () => {
  it('samme input giver samme nøgler, og nøglerne er tydeligt udledte', () => {
    const b = [tænk(), tekst(), kald('c0'), tænk(), kald('c1'), kald('c2'), tænk(), tekst()]
    const a1 = tildelRunder(b), a2 = tildelRunder([...b])
    expect(a1).toEqual(a2)
    expect(a1.map((x) => x?.noegle)).toEqual(['udledt:0', 'udledt:0', 'udledt:0', 'udledt:1', 'udledt:1', 'udledt:1', 'udledt:2', 'udledt:2'])
    expect(a1.every((x) => x?.kilde === 'udledt' && x.noegle.startsWith('udledt:'))).toBe(true)
  })

  it('kald direkte efter kald er én runde (tvetydigt, derfor udledt)', () => {
    expect(tildelRunder([kald('a'), kald('b')]).map((x) => x?.noegle)).toEqual(['udledt:0', 'udledt:0'])
  })

  it('blandet: en blok uden id mellem autoritative arver den forrige og flyttes aldrig', () => {
    const t = tildelRunder([tænk(R(0)), kald('c0'), tænk(R(1))])
    expect(t.map((x) => x?.noegle)).toEqual([R(0), R(0), R(1)])
  })
})

describe('efterfølger og sekvensen thinking → tekst → thinking → kald i samme runde', () => {
  it('sekvensen er én runde, og hvert præfiks giver samme nøgle (ingen omorganisering af det der er vist)', () => {
    const forløb: ContentBlock[] = [tænk(R(0), 1), tekst(R(0)), tænk(R(0), 1), kald('c0', R(0), { roundComplete: true })]
    for (let n = 1; n <= forløb.length; n++) {
      const r = rundeTilstande(forløb.slice(0, n), true)
      expect(r.map((x) => x.noegle)).toEqual([R(0)])
    }
    expect(rundeTilstande(forløb, true)[0]!.blokIndeks).toEqual([0, 1, 2, 3])
  })

  it('efterfølgeren findes når en ny runde, tekst eller leverance er begyndt efter runden', () => {
    expect(rundeTilstande([kald('c0', R(0), { roundComplete: true })], true)[0]!.efterfoelgerFindes).toBe(false)
    // En senere rundes TÆNKNING er ikke en efterfølger (linjen står i nutid som «Tænker» til en tekst, et kald eller en leverance afløser den)
    expect(rundeTilstande([kald('c0', R(0), { roundComplete: true }), tænk(R(1))], true)[0]!.efterfoelgerFindes).toBe(false)
    expect(rundeTilstande([kald('c0', R(0), { roundComplete: true }), tænk(R(1)), kald('c1', R(1))], true)[0]!.efterfoelgerFindes).toBe(true)
    expect(rundeTilstande([kald('c0', R(0), { roundComplete: true }), tekst(R(1))], true)[0]!.efterfoelgerFindes).toBe(true)
    expect(rundeTilstande([kald('c0', R(0), { roundComplete: true }), tekst(R(1), { delivery: 'terminal' })], true)[0]!.efterfoelgerFindes).toBe(true)
  })

  it('final_answer-fasen er leverance, så svaret ikke skifter ejerskab når grænsen ankommer', () => {
    const t = tildelRunder([tekst(R(0), { phase: 'final_answer' })])
    expect(t[0]).toBeNull()
  })
})

describe('aktivitet er adskilt fra identitet og beskrivelse', () => {
  const akt = (b: ContentBlock[], streaming = true) => rundeTilstande(b, streaming)[0]!.aktivitet
  it('tænker → værktøj → venter → færdig for samme runde (samme nøgle hele vejen)', () => {
    expect(akt([tænk(R(0))])).toBe('taenker')
    expect(akt([tænk(R(0), 1), kald('c0', R(0), { status: 'running' })])).toBe('vaerktoej')
    expect(akt([tænk(R(0), 1), kald('c0', R(0), { roundComplete: true })])).toBe('venter')
    expect(akt([tænk(R(0), 1), kald('c0', R(0), { roundComplete: true }), tænk(R(1))])).toBe('venter') // næste rundes tænkning afløser ikke linjen
    expect(akt([tænk(R(0), 1), kald('c0', R(0), { roundComplete: true }), tekst(R(1))])).toBe('faerdig')
    expect(akt([kald('c0', R(0), { roundComplete: true })], false)).toBe('faerdig')
    expect(akt([kald('c0', R(0), { status: 'running' })], false)).toBe('afbrudt')
  })
})

describe('tilstanden afhænger af hvilke blokke der findes, ikke af hvor meget tekst der er vist', () => {
  it('pacet (afkortet) og komplet tekst giver identisk rundetilstand for alle præfikser', () => {
    const fuld: ContentBlock[] = [tænk(R(0), 1), { ...tekst(R(0)), text: 'Jeg læser filen og finder fejlen' } as ContentBlock, kald('c0', R(0), { roundComplete: true }), tænk(R(1)), { ...tekst(R(1)), text: 'Næste syntese' } as ContentBlock]
    const afkortet = (n: number) => fuld.map((b) => (b.type === 'text' ? { ...b, text: b.text.slice(0, n) } : b))
    for (const n of [0, 3, 12, 99]) expect(rundeTilstande(afkortet(n), true)).toEqual(rundeTilstande(fuld, true))
  })
})

describe('samlRunder: en linje der rummer en strækning af runder', () => {
  const tilst = (blocks: ContentBlock[], streaming: boolean, keys: string[]) => samlRunder(rundeTilstande(blocks, streaming).filter((r) => keys.includes(r.noegle)), streaming)
  it('tom liste giver intet, én runde giver rundens egen tilstand', () => {
    expect(samlRunder([], true)).toBeUndefined()
    const [r] = rundeTilstande([kald('a', R(0))], false)
    expect(samlRunder([r!], false)).toBe(r)
  })
  it('mekanisk færdig kun når ALLE er det; efterfølgeren er den SIDSTE rundes', () => {
    const b = [kald('a', R(0), { roundComplete: true }), kald('b', R(1), { status: 'running' })]
    expect(tilst(b, true, [R(0), R(1)])).toMatchObject({ noegle: R(1), mekaniskFaerdig: false, efterfoelgerFindes: false, aktivitet: 'vaerktoej', vaerktoejer: ['a', 'b'] })
  })
  it('alle kald færdige og tekst efter sidste runde: færdig; uden tekst: venter (linjen står aktiv i nutid)', () => {
    const fær = [kald('a', R(0), { roundComplete: true }), kald('b', R(1), { roundComplete: true })]
    expect(tilst(fær, true, [R(0), R(1)])).toMatchObject({ mekaniskFaerdig: true, efterfoelgerFindes: false, aktivitet: 'venter' })
    const medTekst = [...fær, tekst(R(2))]
    expect(tilst(medTekst, true, [R(0), R(1)])).toMatchObject({ mekaniskFaerdig: true, efterfoelgerFindes: true, aktivitet: 'faerdig' })
  })
  it('en åben tanke i NOGEN af runderne gør linjen til «tænker»; en afbrudt tur gør den afbrudt', () => {
    const b = [kald('a', R(0), { roundComplete: true }), tænk(R(1)), kald('b', R(1), { roundComplete: true })]
    expect(tilst(b, true, [R(0), R(1)])).toMatchObject({ taenkerUnderVejs: true, aktivitet: 'taenker' })
    expect(tilst(b, false, [R(0), R(1)])).toMatchObject({ afbrudt: true, aktivitet: 'afbrudt' })
  })
})

describe('efterfoelgerSynlig mod produktionsvejen: den viste liste er et PRÆFIKS af den komplette (2/12-2026)', () => {
  // MessageRow: `visible = codeVisibleBlocks(blocks, paced)`. `paced` er indeks-parallel med `blocks`, og `codeVisibleBlocks` skærer lige efter den første
  // delvist viste tekst — så `synlige[i]` og `komplette[i]` er den SAMME blok (evt. med kortere tekst). Det er den antagelse `efterfoelgerSynlig` bygger på.
  const komplette = [kald('c0', R(0), { roundComplete: true }), { ...tekst(R(1)), text: 'Næste syntese' } as ContentBlock, kald('c1', R(1), { roundComplete: true })]
  const [r0] = rundeTilstande(komplette, true)
  it('efterfølgerens tekst med 0 tegn er IKKE synlig; med ét tegn er den det', () => {
    const tom = [komplette[0]!, { ...komplette[1]!, text: '' } as ContentBlock]
    const eet = [komplette[0]!, { ...komplette[1]!, text: 'N' } as ContentBlock]
    expect(efterfoelgerSynlig(komplette, tom, r0!)).toBe(false)
    expect(efterfoelgerSynlig(komplette, eet, r0!)).toBe(true)
  })
  it('en kort visning (kun rundens eget kald) har ingen synlig efterfølger, og en tom visning heller ikke', () => {
    expect(efterfoelgerSynlig(komplette, komplette.slice(0, 1), r0!)).toBe(false)
    expect(efterfoelgerSynlig(komplette, [], r0!)).toBe(false)
  })
  it('efter et kald følger i virkelige beskeder kun tænkning, tekst eller billede (300 persisterede assistentbeskeder, 2/12-2026): tænkning er aldrig en efterfølger', () => {
    const medTanke = [komplette[0]!, tænk(R(1), 2) as ContentBlock]
    expect(efterfoelgerSynlig([...komplette, tænk(R(1), 2) as ContentBlock], medTanke, r0!)).toBe(false)
  })
})
