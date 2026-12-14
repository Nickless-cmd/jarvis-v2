/**
 * GRUPPEIDENTITET — `roundKey` er den kanoniske grænse.
 *
 * Bjørn 9/12-2026, de syv krav: stabil segment- og gruppeidentitet fra
 * fødslen, genbrug af `round_key` og kanonisk blokidentitet hvor semantikken
 * passer, ingen identitet afledt af mutable indeks/tekst/position, præcis én
 * destination pr. kanonisk element, ingen tab eller duplikering ved append,
 * reconnect eller replay, og arbejde efter en syntese får sit eget segment.
 *
 * Testen måler det der kan måles i modellen: at gruppen er udledt af
 * serverens egen nøgle når den findes, at den ikke rykker når listen vokser
 * eller et hul udfyldes, og at et nyt `roundKey` er den ENESTE måde en ny
 * gruppe opstår.
 */
import { describe, expect, it } from 'vitest'
import { deriveChatFlow, type ChatFlowInput } from './chatFlowModel'
import type { ContentBlock } from './sseProtocol'

const tekst = (
  text: string,
  phase?: 'commentary' | 'final_answer',
  roundKey?: string,
): ContentBlock =>
  ({ type: 'text', text, ...(phase ? { phase } : {}), ...(roundKey ? { roundKey } : {}) }) as ContentBlock

const kald = (id: string, roundKey?: string): ContentBlock =>
  ({ type: 'tool_use', id, name: 'bash', input: {}, ...(roundKey ? { roundKey } : {}) }) as ContentBlock

const svar = (blocks: ContentBlock[], over: Partial<ChatFlowInput> = {}) =>
  deriveChatFlow({
    blocks,
    workingStep: null,
    rundeEtiketter: {},
    tankeResumeer: {},
    finalAnswerStarted: false,
    status: 'working',
    arbejdeEfterSvar: false,
    ...over,
  } as ChatFlowInput)

describe('gruppeidentitet — roundKey er den kanoniske grænse', () => {
  it('to kald med FORSKELLIG roundKey bliver to grupper, ikke én', () => {
    const model = svar([kald('k1', 'run:round:0'), kald('k2', 'run:round:1')])
    expect(model.segmenter).toHaveLength(2)
    expect(model.segmenter.map((s) => s.gruppeId)).toEqual(['run:round:0', 'run:round:1'])
  })

  it('to kald med SAMME roundKey bliver én gruppe', () => {
    const model = svar([kald('k1', 'run:round:0'), kald('k2', 'run:round:0')])
    expect(model.segmenter).toHaveLength(1)
    expect(model.segmenter[0]!.gruppeId).toBe('run:round:0')
    expect(model.segmenter[0]!.blokke).toHaveLength(2)
  })

  it('uden roundKey falder gruppen tilbage til segmentets egen identitet', () => {
    // Ældre server eller persisteret besked fra før feltet. Der opfindes
    // ingen identitet der ikke findes i data.
    const model = svar([kald('k1'), kald('k2')])
    expect(model.segmenter).toHaveLength(1)
    expect(model.segmenter[0]!.gruppeId).toBe(model.segmenter[0]!.id)
  })

  it('append af en ny runde rører IKKE den eksisterende gruppes identitet', () => {
    const foer = svar([kald('k1', 'run:round:0')])
    const efter = svar([kald('k1', 'run:round:0'), kald('k2', 'run:round:1')])
    expect(efter.segmenter[0]!.id).toBe(foer.segmenter[0]!.id)
    expect(efter.segmenter[0]!.gruppeId).toBe(foer.segmenter[0]!.gruppeId)
  })

  it('et udfyldt HUL forskubber positionen men ikke gruppe-id’erne', () => {
    // SSE'en adresserer blokke med eksplicit indeks; en genforbindelse kan
    // efterlade et hul der senere udfyldes. Indekset rykker — nøglen må ikke.
    const medHul = [
      kald('k1', 'run:round:0'),
      undefined as unknown as ContentBlock,
      kald('k2', 'run:round:1'),
    ]
    const udfyldt = [kald('k1', 'run:round:0'), kald('k0', 'run:round:0'), kald('k2', 'run:round:1')]
    const a = svar(medHul)
    const b = svar(udfyldt)
    expect(a.segmenter.map((s) => s.gruppeId)).toEqual(b.segmenter.map((s) => s.gruppeId))
  })

  it('en besvarelse påvirkes ikke af roundKey-grænsen', () => {
    const model = svar([tekst('svar A', 'final_answer'), tekst('svar B', 'final_answer')])
    expect(model.segmenter).toHaveLength(1)
    expect(model.segmenter[0]!.slags).toBe('besvarelse')
  })

  it('arbejde efter en syntese får sit eget segment', () => {
    // Syntesen bærer runde 0; kaldet der følger er runde 1. Det er to
    // grupper, ikke én — uanset at begge er `runde`.
    const model = svar([
      tekst('mellemsyntese', 'commentary', 'run:round:0'),
      kald('k2', 'run:round:1'),
    ])
    expect(model.segmenter.map((s) => s.slags)).toEqual(['runde', 'runde'])
    expect(model.segmenter.map((s) => s.gruppeId)).toEqual(['run:round:0', 'run:round:1'])
  })

  it('replay giver samme gruppe-id’er som den levende liste', () => {
    const blokke = [
      kald('k1', 'run:round:0'),
      tekst('syntese', 'commentary', 'run:round:0'),
      kald('k2', 'run:round:1'),
    ]
    const live = svar(blokke)
    // Replay = samme blokke, ny array-instans, samme data.
    const replay = svar(blokke.map((b) => ({ ...b })))
    expect(replay.segmenter.map((s) => s.gruppeId)).toEqual(live.segmenter.map((s) => s.gruppeId))
    expect(replay.segmenter.map((s) => s.id)).toEqual(live.segmenter.map((s) => s.id))
  })
})
