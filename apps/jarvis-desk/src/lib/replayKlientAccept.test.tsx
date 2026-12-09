/**
 * Replay-accept gennem den faktiske klient: gemt i en database, hentet over
 * HTTP med `getSession`, tegnet med `BlocksRenderer`.
 *
 * Køres af `scripts/run_flade_acceptance.py --scenarie replay`, som starter den
 * isolerede API, gemmer beskeden og sætter `PROBE_REPLAY_*`. Uden dem springes
 * suiten over; scenariet tæller en oversprunget test som en fejl.
 *
 * `blokId` gemmes ikke af serveren — reduceren stempler den kun på live-blokke.
 * Efter genindlæsning måles identiteten derfor som klienten selv udleder den:
 * `tool_use.id`, `roundKey` og segmentnøglerne fra `deriveChatFlow`.
 */
import { readFileSync } from 'node:fs'
import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { getSession } from './api'
import { deriveChatFlow } from './chatFlowModel'
import { streamReducer, initialStreamState, liveBlokke } from './streamReducer'
import { BlocksRenderer } from '../components/rich/BlocksRenderer'
import type { ContentBlock, StreamEvent } from './sseProtocol'

const env = process.env
const aktiv = !!env.PROBE_REPLAY_API

/** Det der skal være ens: type, rækkefølge, identitet, runde og indhold. */
function form(blokke: readonly ContentBlock[]) {
  return blokke
    .filter((b) => b.type !== 'tool_use_summary')
    .map((b) => ({
      type: b.type,
      roundKey: 'roundKey' in b ? b.roundKey : undefined,
      ...(b.type === 'text' ? { text: b.text } : {}),
      // Live ligger argumenterne i `partialJson`, gemt ligger de i `input`.
      // Klientens læsere fletter de to, så sammenligningen gør det samme.
      ...(b.type === 'tool_use'
        ? { id: b.id, name: b.name, input: b.partialJson ? JSON.parse(b.partialJson) : b.input, result: b.result }
        : {}),
    }))
}

/** Fixturens frames gennem reduceren — det brugeren så mens turen kørte. */
function liveFraFixture(): ContentBlock[] {
  const { frames } = JSON.parse(readFileSync('src/lib/__fixtures__/streamFrames.json', 'utf-8')) as { frames: string[] }
  const events = frames.map((f) => JSON.parse(f.slice(f.indexOf('data: ') + 6)) as StreamEvent)
  return liveBlokke(events.reduce(streamReducer, initialStreamState()))
}

async function hent(): Promise<ContentBlock[]> {
  const snapshot = await getSession(
    { apiBaseUrl: env.PROBE_REPLAY_API!, authToken: env.PROBE_REPLAY_TOKEN! },
    env.PROBE_REPLAY_SESSION!,
  )
  const besked = snapshot.messages.find((m) => m.role === 'assistant')
  if (!besked) throw new Error('assistent-beskeden kom ikke tilbage')
  return besked.content
}

const segmenter = (blocks: ContentBlock[]) =>
  deriveChatFlow({ blocks, status: 'done', finalAnswerStarted: true }).segmenter
    .map((s) => ({ id: s.id, gruppeId: s.gruppeId, noegle: s.nøgle }))

describe.skipIf(!aktiv)('replay-accept: gemt besked gennem getSession', () => {
  it('rækkefølge, kald-id og roundKey er som gemt', async () => {
    const gemt = JSON.parse(readFileSync(env.PROBE_REPLAY_GEMT!, 'utf-8')) as Array<Record<string, unknown>>
    const forventet = gemt
      .filter((b) => b.type === 'text' || b.type === 'tool_use')
      .map((b) => {
        const resultat = gemt.find((r) => r.type === 'tool_result' && r.tool_use_id === b.id)
        return {
          type: b.type,
          roundKey: b.round_key,
          ...(b.type === 'text'
            ? { text: b.text }
            : { id: b.id, name: b.name, input: b.input, result: resultat?.content }),
        }
      })
    expect(form(await hent())).toEqual(forventet)
  })

  it('genindlæst struktur er den samme som den streamede', async () => {
    expect(form(await hent())).toEqual(form(liveFraFixture()))
  })

  it('blokidentiteten er stabil over to genindlæsninger', async () => {
    const foerste = segmenter(await hent())
    expect(foerste.length).toBeGreaterThan(0)
    expect(new Set(foerste.map((s) => s.noegle)).size).toBe(foerste.length)
    expect(segmenter(await hent())).toEqual(foerste)
  })

  it('tanke-resuméet overlever genindlæsningen', async () => {
    const etiket = (await hent()).find((b) => b.type === 'tool_use_summary')
    expect(etiket).toMatchObject({ thinking_summary: 'Ville se mappen', preceding_tool_use_ids: ['tool-1'] })
  })

  it('teksterne tegnes i den gemte rækkefølge', async () => {
    const { container } = render(<BlocksRenderer blocks={await hent()} density="full" streaming={false} />)
    const tekst = container.textContent ?? ''
    const foer = tekst.indexOf('Jeg tjekker filen.')
    expect(foer).toBeGreaterThan(-1)
    expect(tekst.indexOf('Der ligger én fil.')).toBeGreaterThan(foer)
  })
})
