/**
 * Replay-accept: en PERSISTERET besked rekonstrueres gennem den faktiske klient.
 *
 * Replay-scenariet i `run_flade_acceptance.py` målte kun at revisioner kan
 * hentes tilbage i orden. Det siger intet om samtalen: en gemt besked bærer sin
 * blokstruktur i `content_json`, og den skal foldes ud igen til præcis den form
 * tråden renderer — med værktøjsresultaterne på deres kald og rundeidentiteten
 * intakt. Målt 9/12-2026: ingen test førte persisteret data gennem klientens
 * egen konvertering.
 *
 * Fixturen er hentet ORDRET fra `chat_messages` i produktionsdatabasen
 * (read-only). Den er ikke opfundet: den har de seks blokke serveren selv
 * skrev — to `tool_use`, to `tool_result` og to `text`, alle med `round_key`
 * fra to forskellige runder.
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { messageToBlocks } from './normalizeMessage'
import type { ContentBlock } from './sseProtocol'

interface PersisteretBesked {
  message_id: string
  role: string
  content: string
  content_json: Array<Record<string, unknown>>
}

const besked: PersisteretBesked = JSON.parse(
  readFileSync(resolve(process.cwd(), 'src/lib/__fixtures__/replayContent.json'), 'utf-8'),
)

type ToolUse = Extract<ContentBlock, { type: 'tool_use' }>
type TextBlok = Extract<ContentBlock, { type: 'text' }>

describe('replay-accept: persisteret besked gennem klientens egen konvertering', () => {
  const blokke = messageToBlocks(besked)

  it('folder værktøjsresultaterne ind på deres kald — de står ikke selvstændigt', () => {
    // Fixturen har 6 persisterede blokke; 2 af dem er resultater der hører til
    // et kald. Render-formen skal derfor være 4, ikke 6.
    expect(besked.content_json).toHaveLength(6)
    expect(blokke).toHaveLength(4)
    expect(blokke.map((b) => b.type)).toEqual(['tool_use', 'tool_use', 'text', 'text'])
  })

  it('bevarer hvert resultats indhold på det kald det hører til', () => {
    const kald = blokke.filter((b): b is ToolUse => b.type === 'tool_use')
    const persisteredeResultater = besked.content_json.filter((b) => b.type === 'tool_result')

    expect(kald).toHaveLength(2)
    for (const resultat of persisteredeResultater) {
      const match = kald.find((k) => k.id === String(resultat.tool_use_id))
      expect(match, `intet kald for ${String(resultat.tool_use_id)}`).toBeDefined()
      expect(match!.result).toBe(String(resultat.content ?? ''))
      expect(match!.status).toBe('done')
    }
    // Resultatet er ikke tabt eller tomt undervejs.
    expect(kald.every((k) => (k.result ?? '').length > 0)).toBe(true)
  })

  it('bevarer rundeidentiteten fra serverens round_key på hver blok', () => {
    for (const blok of blokke) {
      expect((blok as { roundKey?: string }).roundKey).toMatch(/:round:\d+$/)
    }
    const runder = new Set(blokke.map((b) => (b as { roundKey?: string }).roundKey))
    // Fixturen spænder over to runder: værktøjskaldene i den første, svaret i den anden.
    expect(runder.size).toBe(2)
    const kaldRunde = (blokke[0] as { roundKey?: string }).roundKey
    const svarRunde = (blokke[2] as { roundKey?: string }).roundKey
    expect(kaldRunde).not.toBe(svarRunde)
  })

  it('dublerer intet: hver blok-identitet optræder præcis én gang', () => {
    const kaldIder = blokke
      .filter((b): b is ToolUse => b.type === 'tool_use')
      .map((b) => b.id)
    expect(new Set(kaldIder).size).toBe(kaldIder.length)

    const tekster = blokke
      .filter((b): b is TextBlok => b.type === 'text')
      .map((b) => b.text)
    expect(new Set(tekster).size).toBe(tekster.length)
  })

  it('bevarer den persisterede tekst uændret — replay må ikke omskrive historikken', () => {
    const tekster = blokke
      .filter((b): b is TextBlok => b.type === 'text')
      .map((b) => b.text)
    const persisteretTekst = besked.content_json
      .filter((b) => b.type === 'text')
      .map((b) => String(b.text ?? ''))
    expect(tekster).toEqual(persisteretTekst)
  })

  it('er deterministisk: samme persisterede data giver samme struktur ved genindlæsning', () => {
    const igen = messageToBlocks(JSON.parse(JSON.stringify(besked)))
    expect(JSON.stringify(igen)).toBe(JSON.stringify(blokke))
  })
})
