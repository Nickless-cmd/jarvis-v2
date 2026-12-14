/**
 * En NY arbejdsstrækning efter en syntese kan begynde med TÆNKNING (2/12-2026). Den rigtige strøm giver rækkefølgen tekst → tænkning → værktøjskald i samme runde, og
 * kaldet kan komme sekunder efter tænkningen; før fødtes strækningens linje først ved kaldet (4-6 s uden aktiv linje i harnessen: scenarie D og E). Tænkning efter en SYNTESE
 * fødder derfor linjen straks. Tænkning midt i en strækning (situation A: kald → tænkning → kald) bufres stadig, så der ikke opstår en separat tænkelinje.
 */
import { describe, expect, it } from 'vitest'
import { opdel, opdelArbejdsrunder } from './raekkeModel'
import type { ContentBlock } from './sseProtocol'

const R = (n: number) => `run:round:${n}`
const tænk = (n: number, seconds?: number): ContentBlock => ({ type: 'thinking', thinking: 'x', roundKey: R(n), ...(seconds != null ? { seconds } : {}) } as ContentBlock)
const tekst = (n: number, t = 'Syntese'): ContentBlock => ({ type: 'text', text: t, phase: 'commentary', roundKey: R(n), code_answer_protocol: 1 } as ContentBlock)
const kald = (n: number, id: string): ContentBlock => ({ type: 'tool_use', id, name: 'bash', input: {}, status: 'done', roundKey: R(n), roundComplete: true } as ContentBlock)
const form = (blokke: ContentBlock[]) => opdelArbejdsrunder(opdel(blokke, true, false, true).arbejde, true, false)
  .map((s) => (s.slags === 'runde' ? `runde[${s.elementer.map((e) => (e.slags === 'blok' ? e.blok.type : e.slags)).join(',')}]` : s.slags))

describe('tænkning efter en syntese fødder strækningens linje straks (situation B)', () => {
  it('kald → syntese → tænkning: tænkningen får sin egen linje med det samme, og kaldet kommer ind i den', () => {
    expect(form([kald(0, 'a'), tekst(1), tænk(1)])).toEqual(['runde[tool_use]', 'syntese', 'runde[thinking]'])
    expect(form([kald(0, 'a'), tekst(1), tænk(1), kald(1, 'b')])).toEqual(['runde[tool_use]', 'syntese', 'runde[thinking,tool_use]'])
  })

  it('SITUATION A er uændret: kald → tænkning → kald (ingen syntese imellem) er ÉN linje og bufres til kaldet kommer', () => {
    expect(form([kald(0, 'a'), tænk(1)])).toEqual(['runde[tool_use]'])
    expect(form([kald(0, 'a'), tænk(1), kald(1, 'b')])).toEqual(['runde[tool_use,thinking,tool_use]'])
  })

  it('tænkning før en senere rundes TEKST bufres stadig (runden hører til den næste linje, ikke den forrige)', () => {
    // kald(0) → tænkning(1) → tekst(1) → kald(1): tænkningen er rundens egen og står i rundens linje, ikke i strækningen før teksten
    expect(form([kald(0, 'a'), tænk(1), tekst(1), kald(1, 'b')])).toEqual(['runde[tool_use]', 'syntese', 'runde[thinking,tool_use]'])
  })

  it('flere tænkeblokke i den nye strækning hører til samme linje', () => {
    expect(form([kald(0, 'a'), tekst(1), tænk(1, 2), tænk(1)])).toEqual(['runde[tool_use]', 'syntese', 'runde[thinking,thinking]'])
  })
})
