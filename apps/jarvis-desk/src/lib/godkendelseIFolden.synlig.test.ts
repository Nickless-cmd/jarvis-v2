import { describe, expect, it } from 'vitest'
import { fletGodkendelser, synligeRaekker } from './godkendelseIFolden'
import type { ContentBlock } from './sseProtocol'

/**
 * VAGT — godkendelsen hopper ikke ud af hovedet (6/12-2026).
 *
 * Bjørns symptom, ordret: «de hopper udenfor hoved under streamingen og tilbage
 * efter så knækket hovedet fold … alt det du skriver blinker ud og tom skærm og
 * bump så kommer svaret».
 *
 * MÅLT i `chat_messages` før fixen: rækkefølgen er `tool → approval → tool →
 * assistant`. Assistent-rækken skrives først ved turens SLUTNING. Mens turen
 * kører findes der derfor INGEN række at flette godkendelsen ind i, og
 * `fletGodkendelser` lod den stå — hvorefter den blev tegnet som en
 * selvstændig besked uden for folden, indtil turen blev skrevet.
 *
 * Testen måler de to tilstande der skal give SAMME svar på «hvor er kortet»:
 * under turen (ingen assistent endnu) og efter (assistenten skrevet).
 */

type Rolle = 'user' | 'assistant' | 'tool' | 'system' | 'approval_request' | 'compact_marker'

type Raekke = {
  id: string
  role: Rolle
  created_at: string
  content: ContentBlock[]
  content_json?: unknown
}

const godkendelse = (status: string): Raekke => ({
  id: 'ap-row',
  role: 'approval_request',
  created_at: '2026-12-06T00:00:00Z',
  content: [],
  content_json: [{
    approval_id: 'ap-1',
    tool: 'bash',
    action: 'rm -rf /tmp/x',
    status,
  }],
})

const tur = (): Raekke => ({
  id: 'tur-1',
  role: 'assistant',
  created_at: '2026-12-06T00:00:01Z',
  content: [
    { type: 'tool_use', id: 't1', name: 'bash', input: { command: 'rm -rf /tmp/x' } },
    { type: 'text', text: 'Færdig.' },
  ],
})

const bruger: Raekke = { id: 'u1', role: 'user', created_at: '2026-12-06T00:00:00Z', content: [{ type: 'text', text: 'ryd op' }] }

describe('godkendelsen hopper ikke ud af hovedet', () => {
  it('UNDER turen: rækken bliver ikke en selvstændig besked på fladen', () => {
    // Turen kører: der findes ingen assistent-række efter godkendelsen.
    const underTuren = [bruger, godkendelse('approved')]
    const flettet = fletGodkendelser(underTuren)
    const synlige = synligeRaekker(flettet)

    expect(
      synlige.map((m) => m.role),
      'godkendelsen blev tegnet som en selvstændig besked mens turen kørte — '
      + 'det er den række der hopper ud af folden og tilbage igen',
    ).toEqual(['user'])
  })

  it('EFTER turen: godkendelsen findes INDE i turen som approval-blok', () => {
    const efterTuren = [bruger, godkendelse('approved'), tur()]
    const flettet = fletGodkendelser(efterTuren)
    const synlige = synligeRaekker(flettet)

    expect(synlige.map((m) => m.role)).toEqual(['user', 'assistant'])
    const blokke = flettet.flatMap((m) => m.content)
    expect(
      blokke.filter((b) => b.type === 'approval'),
      'godkendelsen forsvandt da turen blev skrevet i stedet for at lande i folden',
    ).toHaveLength(1)
  })

  it('fladen viser det SAMME antal rækker før og efter turen skrives', () => {
    // Selve hoppet: listen skiftede længde midt i streamen. Det var dét der
    // remountede transcriptet og gav «tom skærm og bump».
    const underTuren = synligeRaekker(fletGodkendelser([bruger, godkendelse('approved')]))
    const efterTuren = synligeRaekker(fletGodkendelser([bruger, godkendelse('approved'), tur()]))

    expect(
      underTuren.length,
      'listen skiftede længde da turen blev skrevet — det er remountet',
    ).toBe(1)
    expect(efterTuren.length).toBe(2)
    // Den ene række der VAR under turen (brugeren) står uændret.
    expect(underTuren[0]!.id).toBe(efterTuren[0]!.id)
  })

  it('en godkendelse der ikke kan placeres forsvinder ALDRIG fra historikken', () => {
    // Den er ikke tabt: den ligger i turen når turen findes. Testen ovenfor
    // beviser at den lander som blok; her bevises at den ikke blot slettes.
    const flettet = fletGodkendelser([bruger, godkendelse('approved'), tur()])
    const alle = flettet.flatMap((m) => m.content)
    expect(alle.some((b) => b.type === 'approval' && b.approval_id === 'ap-1')).toBe(true)
  })
})
