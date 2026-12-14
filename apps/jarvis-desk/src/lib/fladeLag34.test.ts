import { describe, expect, it } from 'vitest'
import { kompilérFlade } from './fladeProgram'
import { fladeStatus, settleKontrol, taelElementer, vaelgVisning } from './fladeVisning'

const box = (...born: unknown[]) => JSON.stringify({ type: 'box', title: 'T', children: born })

describe('kompilérFlade (DIL lag 3)', () => {
  it('lægger tekster i konstanttabellen og bygger et flat program', () => {
    const p = kompilérFlade(box({ type: 'callout', text: 'hej' }))
    expect(p?.program.map((i) => i.type)).toEqual(['box', 'callout'])
    expect(p?.konstanter).toContain('hej')
  })

  it('én fejl dræber ét element, ikke fladen', () => {
    const p = kompilérFlade(box({ type: 'callout', text: 'ok' }, { type: 'callout', text: '{#each nope som x}{x}{/each}' }))
    expect((p?.rod.children as unknown[]).length).toBe(1)
    expect(p?.diagnostik).toHaveLength(1)
  })

  it('roden fjernes ikke, selv når den selv fejler', () => {
    const p = kompilérFlade(JSON.stringify({ type: 'callout', text: '{#if }' }))
    expect(p?.rod.type).toBe('callout')
    expect(p?.diagnostik).toHaveLength(1)
  })

  it('trunkerer halv JSON til sidste komplette barn (S2)', () => {
    const p = kompilérFlade('{"type":"box","children":[{"type":"callout","text":"a"},{"type":"callout","te', true)
    expect(p?.trunkeret).toBe(true)
    expect((p?.rod.children as unknown[]).length).toBe(1)
  })

  it('roden trunkeres ikke: en halv rod uden type giver null', () => {
    expect(kompilérFlade('{"type":"bo', true)).toBeNull()
    // Ingen komplet konstruktion endnu => intet sikkert klippepunkt => intet at tegne (ikke en gættet rod)
    expect(kompilérFlade('{"type":"box","children":[', true)).toBeNull()
  })

  it('uden delvis er halv JSON null', () => {
    expect(kompilérFlade('{"type":"box","children":[', false)).toBeNull()
  })

  // MÅLT 5/12-2026 (state/flade_log.jsonl, 12:06:54.531): prosa på SAMME linje som
  // det afsluttende hegn blev regnet for indhold i blokken, `JSON.parse` kastede,
  // og uden for streaming blev fladen `null` → «Fladen kunne ikke tegnes».
  it('tegner fladen når prosa står på samme linje som det afsluttende hegn', () => {
    const json = JSON.stringify({
      type: 'comparison', title: 'T', columns: ['a', 'b'],
      rows: [{ label: 'x', values: ['1', '2'] }],
    })
    const raa = `${json}\n\`\`\` **Prosa på samme linje.** Resten af beskeden her.`
    const p = kompilérFlade(raa)
    expect(p).not.toBeNull()
    expect(p?.rod.type).toBe('comparison')
    expect((p?.rod.rows as unknown[]).length).toBe(1)
    // Klippet er en hale-fjernelse, ikke en trunkering af en halv blok.
    expect(p?.trunkeret).toBe(false)
  })

  it('klipper ikke en velformet blok hvis tekst selv indeholder et hegn', () => {
    const ren = JSON.stringify({ type: 'callout', text: 'brug ``` som hegn' })
    expect(kompilérFlade(ren)?.konstanter).toContain('brug ``` som hegn')
  })

  it('halv JSON med hegn-hale trunkeres stadig under streaming', () => {
    const p = kompilérFlade('{"type":"box","children":[{"type":"callout","text":"a"},{"type":"callout","te\n``` prosa', true)
    expect(p?.trunkeret).toBe(true)
    expect((p?.rod.children as unknown[]).length).toBe(1)
  })
})

describe('fladeVisning (DIL lag 4)', () => {
  it('lader det sidst virkende stå når det nye fejler', () => {
    expect(vaelgVisning(null, { a: 1 })).toEqual({ spec: { a: 1 }, fallback: true })
    expect(vaelgVisning({ b: 2 }, { a: 1 })).toEqual({ spec: { b: 2 }, fallback: false })
    expect(vaelgVisning(null, null)).toEqual({ spec: null, fallback: false })
  })

  it('S1: skiller kilden fra beskeden', () => {
    const b = { fallback: false, afvigelser: [] as string[] }
    expect(fladeStatus({ ...b, isSourceStreaming: true, hostMessageIsStreaming: true })).toBe('fladen skrives…')
    expect(fladeStatus({ ...b, isSourceStreaming: false, hostMessageIsStreaming: true })).toBe('fladen er færdig — beskeden skrives stadig')
    expect(fladeStatus({ ...b, isSourceStreaming: false, hostMessageIsStreaming: false })).toBeNull()
  })

  it('S3: finder elementer der ikke blev tegnet', () => {
    const p = kompilérFlade(box({ type: 'callout', text: 'a' }, { type: 'callout', text: 'b' }))!
    expect(taelElementer(p.rod)).toBe(3)
    expect(settleKontrol(p, p.rod, 'a b').ok).toBe(true)
    const r = settleKontrol(p, { type: 'box', children: [{ type: 'callout' }] }, 'a')
    expect(r.ok).toBe(false)
    expect(r.afvigelser[0]).toBe('1 af 3 elementer blev ikke tegnet')
    expect(settleKontrol(p, p.rod, '  ').afvigelser).toContain('fladen blev tegnet uden synlig tekst')
  })
})
