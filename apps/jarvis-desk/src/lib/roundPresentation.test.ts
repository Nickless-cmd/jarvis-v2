import { describe, expect, it } from 'vitest'
import type { ContentBlock } from './sseProtocol'
import { placePublishedSurfaces, projectRounds, type PresentationNode, type RoundPresentation } from './roundPresentation'

const tool = (n: number, id = `t${n}`): ContentBlock =>
  ({ type: 'tool_use', id, name: 'read', input: {}, status: 'done', roundKey: `run:round:${n}` })
const text = (t: string, extra: Record<string, unknown> = {}): ContentBlock =>
  ({ type: 'text', text: t, roundKey: 'run:round:x', ...extra }) as ContentBlock
const card: ContentBlock = { type: 'image', url: 'c.png', delivery: 'terminal' } as unknown as ContentBlock

describe('placerede publiceringer', () => {
  const image: ContentBlock = { type: 'image', attachment_id: 'pic', src: 'data:image/png;base64,AAAA', delivery: 'published' }
  const answer = text('Før ⟦flade:pic⟧ efter', { phase: 'final_answer', code_answer_start: true, blokId: 'answer' }) as Extract<ContentBlock, { type: 'text' }>
  it('venter på den synlige front, og holder samme rækkefølge efter markøren', () => {
    const source = [tool(0), image, answer]
    const before = placePublishedSurfaces(source, [source[0]!, image, { ...answer, text: 'Før ⟦flade:' }], false)
    expect(before.blocks.map(b => b.type)).toEqual(['tool_use', 'text', 'image', 'text'])
    expect(before.visible[1]).toMatchObject({ type: 'text', text: 'Før ' })
    expect(before.visible[2]).toBeUndefined()
    const after = placePublishedSurfaces(source, source, false)
    expect(after.visible[2]).toMatchObject({ ...image, delivery: 'terminal' })
    expect(after.blocks.map(b => b.type)).toEqual(['tool_use', 'text', 'image', 'text'])
  })
  it('holder en ikke-placeret publicering tilbage indtil strømmen er afsluttet', () => {
    const blocks = [tool(0), image, text('Svaret', { phase: 'final_answer', code_answer_start: true })]
    const pending = placePublishedSurfaces(blocks, blocks, false)
    expect(pending.blocks.map(b => b.type)).toEqual(['tool_use', 'text'])
    expect(pending.visible.some(b => b?.type === 'image')).toBe(false)
    expect(placePublishedSurfaces(blocks, blocks, true).blocks.map(b => b.type)).toEqual(['tool_use', 'text', 'image'])
  })
  it.each(['image', 'video'] as const)('holder sent publiceret %s tilbage til efter sidste syntese', type => {
    const media = { type, attachment_id: 'late', delivery: 'published' } as ContentBlock
    const source = [tool(0), text('Svar', { code_answer_start: true }), tool(1), media, text('Tilføjelse')]
    expect(placePublishedSurfaces(source, source, false).visible.some(b => b?.type === type)).toBe(false)
    const done = placePublishedSurfaces(source, source, true)
    expect(done.blocks.map(b => b.type)).toEqual(['tool_use', 'text', 'tool_use', 'text', type])
    expect(done.blocks.at(-1)).toMatchObject({ delivery: 'terminal' })
  })
  it('viser ikke et ufærdigt markeringsfragment mens tekst ankommer', () => {
    const blocks = [tool(0), image, text('Før ⟦flad', { phase: 'final_answer', code_answer_start: true })]
    expect(placePublishedSurfaces(blocks, blocks, false).visible[1]).toMatchObject({ type: 'text', text: 'Før ' })
  })
  it.each(['image', 'video', 'file'] as const)('bruger samme markerede slot til %s', type => {
    const surface = { type, attachment_id: 'pic', filename: 'resultat', delivery: 'published' } as ContentBlock
    const source = [tool(0), surface, answer]
    const result = placePublishedSurfaces(source, source, false)
    expect(result.blocks.map(b => b.type)).toEqual(['tool_use', 'text', type, 'text'])
    expect(result.visible[2]).toMatchObject({ ...surface, delivery: type === 'file' ? 'published' : 'terminal' })
  })
  it('monterer kun én flade når den samme markør gentages', () => {
    const repeated = text('A ⟦flade:pic⟧ B ⟦flade:pic⟧ C', { phase: 'final_answer', code_answer_start: true })
    const source = [tool(0), image, repeated]
    const result = placePublishedSurfaces(source, source, false)
    expect(result.blocks.filter(block => block?.type === 'image')).toHaveLength(1)
  })
})

it.each(['settled', 'failed', 'cancelled'] as const)('holder arbejde uden svar synligt efter %s', phase => {
  const projection = projectRounds({ blocks: [tool(0)], phase })
  expect(projection.answerStarted).toBe(false)
  expect(projection.headOpen).toBe(true)
  expect(projection.nodes.some(node => node.kind === 'round' && node.slotVisible)).toBe(true)
})

// R0 M R1 A card R2 B R3 C R4 D R5 E
function golden(): { blocks: ContentBlock[]; labels: Record<number, string> } {
  const blocks: ContentBlock[] = [
    tool(0), text('M', { phase: 'commentary', blokId: 'M' }),
    tool(1), text('A', { code_answer_start: true, blokId: 'A' }), card,
    tool(2), text('B', { blokId: 'B' }),
    tool(3), text('C', { blokId: 'C' }),
    tool(4), text('D', { blokId: 'D' }),
    tool(5), text('E', { blokId: 'E' }),
  ]
  const labels: Record<number, string> = { 1: 'M', 3: 'A', 4: 'kort', 6: 'B', 8: 'C', 10: 'D', 12: 'E' }
  return { blocks, labels }
}

function label(n: PresentationNode, labels: Record<number, string>): string {
  if (n.kind === 'head') return 'head'
  if (n.kind === 'round') return `R${n.roundKey.split(':').pop()}`
  return labels[n.blockIndex] ?? '?'
}
const seq = (ns: PresentationNode[], l: Record<number, string>) => ns.map(n => label(n, l)).join(' > ')

/** Det der faktisk vises nu (afgøres af `slotVisible`) — testhjælper, ikke en produktionseksport. */
const visibleNodes = (p: RoundPresentation): PresentationNode[] => p.nodes.filter(n => n.slotVisible)

describe('roundPresentation — seks-runde golden', () => {
  const { blocks, labels } = golden()

  it('lukket: head > A > kort > B > C > D > E', () => {
    const p = projectRounds({ blocks, phase: 'settled' })
    expect(p.headOpen).toBe(false)
    expect(seq(visibleNodes(p), labels)).toBe('head > A > kort > B > C > D > E')
    expect(p.activeRoundKey).toBeNull()
  })

  it('udvidet: head > R0 > M > R1 > A > kort > R2 > B > R3 > C > R4 > D > R5 > E', () => {
    const p = projectRounds({ blocks, phase: 'settled', manualOpen: true })
    expect(seq(visibleNodes(p), labels)).toBe('head > R0 > M > R1 > A > kort > R2 > B > R3 > C > R4 > D > R5 > E')
  })

  it('R2–R5 kopieres aldrig ind under head; kun R0/R1 er tidlige', () => {
    const p = projectRounds({ blocks, phase: 'settled', manualOpen: true })
    const head = p.nodes[0]
    expect(head?.kind === 'head' && head.earlyRoundKeys).toEqual(['run:round:0', 'run:round:1'])
    const lateKeys = p.nodes.filter(n => n.kind === 'round' && n.slot === 'late').map(n => (n as { roundKey: string }).roundKey)
    expect(lateKeys).toEqual(['run:round:2', 'run:round:3', 'run:round:4', 'run:round:5'])
    // hver runde optræder præcis én gang
    const keys = p.nodes.map(n => n.key)
    expect(new Set(keys).size).toBe(keys.length)
    // sene runder står mellem de svar der omgav dem
    const order = seq(p.nodes, labels).split(' > ')
    expect(order.indexOf('R2')).toBe(order.indexOf('kort') + 1)
    expect(order.indexOf('B')).toBe(order.indexOf('R2') + 1)
  })

  it('identisk input giver identisk projektion (samme model for Chat og Code)', () => {
    const a = projectRounds({ blocks, phase: 'settled' })
    const b = projectRounds({ blocks: structuredClone(blocks), phase: 'settled' })
    expect(b).toEqual(a)
  })
})

describe('roundPresentation — livscyklus (UF-V01..V04)', () => {
  const { blocks, labels } = golden()
  const upTo = (n: number, patch?: (b: ContentBlock[]) => void) => { const b = structuredClone(blocks.slice(0, n)); patch?.(b); return b }
  const empty = (b: ContentBlock) => ({ ...b, text: '' }) as ContentBlock

  it('0s: head åbent, R0 aktiv', () => {
    const p = projectRounds({ blocks: upTo(1), phase: 'working' })
    expect(p.headOpen).toBe(true)
    expect(p.activeRoundKey).toBe('run:round:0')
    expect(seq(visibleNodes(p), labels)).toBe('head > R0')
  })

  it('M modtaget men ikke synlig: R0 aktiv; første synlige tegn: R0 viger, head åbent', () => {
    const src = upTo(2)
    const hidden = projectRounds({ blocks: src, visibleBlocks: [src[0]!, empty(src[1]!)], phase: 'working' })
    expect(hidden.activeRoundKey).toBe('run:round:0')
    const shown = projectRounds({ blocks: src, visibleBlocks: [src[0]!, { ...src[1], text: 'M' } as ContentBlock], phase: 'working' })
    expect(shown.activeRoundKey).toBeNull()
    expect(shown.headOpen).toBe(true)
  })

  it('R1 kommer EFTER M og er den eneste aktive', () => {
    const p = projectRounds({ blocks: upTo(3), phase: 'working' })
    expect(p.activeRoundKey).toBe('run:round:1')
    expect(p.nodes.filter(n => n.kind === 'round' && n.active)).toHaveLength(1)
    expect(seq(visibleNodes(p), labels)).toBe('head > R0 > M > R1')
  })

  it('en fremtidig runde bag pacingfronten overtager ikke den synlige runde', () => {
    const src = [tool(0), text('Syntese', { phase: 'commentary' }), tool(1)]
    const p = projectRounds({ blocks: src, visibleBlocks: [src[0]!], phase: 'working' })
    expect(p.activeRoundKey).toBe('run:round:0')
    expect(p.nodes.filter(n => n.kind === 'round' && n.active)).toHaveLength(1)
    expect(p.nodes.filter(n => n.kind === 'round' && n.slotVisible)).toHaveLength(1)
  })

  it('svar der endnu ikke er nået af pacingfronten vises ikke i projektionen', () => {
    const src = [tool(0), text('Svar', { code_answer_start: true })]
    const p = projectRounds({ blocks: src, visibleBlocks: [src[0]!], phase: 'working' })
    expect(p.nodes.find(n => n.kind === 'answer')?.slotVisible).toBe(false)
  })

  it('terminal markør uden synlig A: head lukker IKKE (UF-A07)', () => {
    const src = upTo(4)
    const p = projectRounds({ blocks: src, visibleBlocks: [...src.slice(0, 3), empty(src[3]!)], phase: 'working' })
    expect(p.boundaryIndex).toBe(3)
    expect(p.answerStarted).toBe(false)
    expect(p.headOpen).toBe(true)
  })

  it('første synlige tegn i A: head lukker i samme projektion (UF-A08)', () => {
    const src = upTo(4)
    const p = projectRounds({ blocks: src, visibleBlocks: src, phase: 'working' })
    expect(p.answerStarted).toBe(true)
    expect(p.headOpen).toBe(false)
  })

  it('en produceret men ikke leveret flade efter svargrænsen er ikke en autoritativ leverance', () => {
    const surface = { type: 'image', url: 'produced.png' } as unknown as ContentBlock
    const src = [tool(0), text('Svar', { code_answer_start: true }), surface]
    const p = projectRounds({ blocks: src, phase: 'working' })
    const node = p.nodes.find(n => n.kind === 'surface')
    expect(node && node.kind === 'surface' && node.delivered).toBe(false)
  })

  it('en ikke-synlig flade bag pacingfronten starter ikke svaret', () => {
    const delivered = { type: 'image', url: 'delivered.png', delivery: 'terminal' } as unknown as ContentBlock
    const src = [tool(0), delivered]
    const p = projectRounds({ blocks: src, visibleBlocks: [src[0]!, undefined as unknown as ContentBlock], phase: 'working' })
    expect(p.answerStarted).toBe(false)
    expect(p.headOpen).toBe(true)
  })

  it('manuel åbning overlever answerStarted', () => {
    const p = projectRounds({ blocks: upTo(4), phase: 'working', manualOpen: true })
    expect(p.headOpen).toBe(true)
  })

  it('sen runde R2: aktiv linje under A/kort, uden for lukket head, head genåbner ikke', () => {
    const p = projectRounds({ blocks: upTo(6), phase: 'working' })
    expect(p.headOpen).toBe(false)
    expect(p.activeRoundKey).toBe('run:round:2')
    expect(seq(visibleNodes(p), labels)).toBe('head > A > kort > R2')
  })

  it('B synlig: R2 viger og kollapser i egen slot; A uændret', () => {
    const p = projectRounds({ blocks: upTo(7), phase: 'working' })
    expect(p.activeRoundKey).toBeNull()
    expect(seq(visibleNodes(p), labels)).toBe('head > A > kort > B')
  })

  it('B modtaget men ikke synlig: R2 beholder linjen (ingen foregrebet handoff)', () => {
    const src = upTo(7)
    const p = projectRounds({ blocks: src, visibleBlocks: [...src.slice(0, 6), empty(src[6]!)], phase: 'working' })
    expect(p.activeRoundKey).toBe('run:round:2')
  })

  it('hver sen runde R3..R5 har præcis én aktiv linje og aldrig to', () => {
    for (const n of [8, 10, 12]) {
      const p = projectRounds({ blocks: upTo(n), phase: 'working' })
      expect(p.nodes.filter(x => x.kind === 'round' && x.active)).toHaveLength(1)
      expect(p.headOpen).toBe(false)
    }
  })

  it('afsluttet tur: nul aktive linjer også med fejl/afbrud', () => {
    for (const phase of ['settled', 'failed', 'cancelled'] as const) {
      expect(projectRounds({ blocks: upTo(6), phase }).activeRoundKey).toBeNull()
    }
  })

  it('leveret kort forbliver, også i lukket fold; arbejdsartefakt før grænsen skjules', () => {
    const withEarlyArtifact = [tool(0), { type: 'image', url: 'artifact.png' } as unknown as ContentBlock, ...blocks.slice(2)]
    const p = projectRounds({ blocks: withEarlyArtifact, phase: 'settled' })
    const surfaces = p.nodes.filter(n => n.kind === 'surface')
    expect(surfaces.map(s => (s as { delivered: boolean }).delivered)).toEqual([false, true])
    expect(surfaces.map(s => s.slotVisible)).toEqual([false, true])
  })
})

describe('roundPresentation — mellemregninger (side-3b9474ff3b)', () => {
  const commentary = (t: string, i: number): ContentBlock =>
    ({ type: 'text', text: t, phase: 'commentary', roundKey: `run:round:${i}` }) as ContentBlock

  it('færdig tur uden svargrænse: commentary har egen synlig slot i lukket fold', () => {
    const blocks = [tool(0), commentary('mellem 1', 0), tool(1), commentary('mellem 2', 1)]
    const p = projectRounds({ blocks, phase: 'settled' })
    // slutteksten efter sidste værktøjskald er svaret (finishedAnswerIndex); mellemregning 1 står selvstændigt.
    const syn = p.nodes.filter(n => n.kind === 'synthesis')
    expect(syn).toHaveLength(1)
    expect(syn[0]?.slotVisible).toBe(true)
    expect(visibleNodes(p).some(n => n.kind === 'round')).toBe(false)
  })

  it('alle-commentary tur uden tool efter sidste tekst: ingen mellemregning begraves', () => {
    const blocks = [tool(0), commentary('a', 0), commentary('b', 0), commentary('c', 0)]
    const p = projectRounds({ blocks, phase: 'settled' })
    const texts = p.nodes.filter(n => n.kind === 'synthesis' || n.kind === 'answer')
    expect(texts.every(n => n.slotVisible)).toBe(true)
    expect(texts).toHaveLength(3)
  })

  it('live tur: commentary før grænsen ejes af det åbne head', () => {
    const p = projectRounds({ blocks: [tool(0), commentary('x', 0)], phase: 'working' })
    const syn = p.nodes.find(n => n.kind === 'synthesis')
    expect(syn && syn.kind === 'synthesis' && syn.owner).toBe('head')
    expect(syn?.slotVisible).toBe(true)
  })
})

describe('roundPresentation — normalisering af gammelt input', () => {
  it('afsluttet tur uden svarstempel: sluttekst er svar, åbning bliver i folden', () => {
    const blocks = [
      { type: 'text', text: 'åbning', roundKey: 'r:round:0' },
      { type: 'tool_use', id: 't', name: 'x', input: {}, status: 'done', roundKey: 'r:round:0' },
      { type: 'text', text: 'slut', roundKey: 'r:round:1' },
    ] as ContentBlock[]
    const p = projectRounds({ blocks, phase: 'settled' })
    expect(p.boundaryIndex).toBe(2)
    expect(visibleNodes(p).map(n => n.kind)).toEqual(['head', 'answer'])
  })

  it('persisteret uden roundKey: afledt legacy-nøgle, stabil og markeret', () => {
    const blocks = [
      { type: 'tool_use', id: 'a', name: 'x', input: {}, status: 'done' },
      { type: 'tool_use', id: 'b', name: 'x', input: {}, status: 'done' },
      { type: 'text', text: 'svar', phase: 'final_answer' },
    ] as ContentBlock[]
    const p1 = projectRounds({ blocks, phase: 'settled' })
    const p2 = projectRounds({ blocks, phase: 'settled' })
    const rounds = p1.nodes.filter(n => n.kind === 'round')
    expect(rounds).toHaveLength(1)
    expect(rounds[0]?.kind === 'round' && rounds[0].legacy).toBe(true)
    expect(p2.nodes.map(n => n.key)).toEqual(p1.nodes.map(n => n.key))
  })

  it('tur uden værktøjer: ingen head, tekst er svar', () => {
    const p = projectRounds({ blocks: [{ type: 'text', text: 'hej' }] as ContentBlock[], phase: 'settled' })
    expect(p.nodes.map(n => n.kind)).toEqual(['answer'])
  })

  it('mutér ikke input', () => {
    const { blocks } = golden()
    const snap = JSON.stringify(blocks)
    projectRounds({ blocks, phase: 'settled', manualOpen: true })
    expect(JSON.stringify(blocks)).toBe(snap)
  })
})

describe('roundPresentation — type-guard', () => {
  it('projektion er et RoundPresentation', () => {
    const p: RoundPresentation = projectRounds({ blocks: [], phase: 'working' })
    // UF-V01: hovedet er synligt fra start mens turen arbejder, uden runde endnu.
    expect(p.nodes.map(n => n.kind)).toEqual(['head'])
    expect(p.activeRoundKey).toBeNull()
  })
})

describe('roundPresentation — leveringskontrakten for flader', () => {
  const work = tool(0)
  const answer = text('Svaret', { code_answer_start: true, blokId: 'A' })
  const surface = (extra: Record<string, unknown> = {}): ContentBlock => ({ type: 'image', url: 'c.png', ...extra }) as unknown as ContentBlock
  const surfaceOf = (p: RoundPresentation) => p.nodes.filter(n => n.kind === 'surface')[0] as Extract<PresentationNode, { kind: 'surface' }>

  it('publicering er ikke levering: fladen venter på den synlige svarfront', () => {
    const flade = surface({ delivery: 'published', attachment_id: 'pic' })
    const blocks = [work, flade, answer]
    const before = projectRounds({ blocks, visibleBlocks: [work, flade], phase: 'working' })
    expect(before.answerStarted).toBe(false)
    expect(before.headOpen).toBe(true)
    expect(surfaceOf(before).delivered).toBe(false)
    expect(surfaceOf(before).slotVisible).toBe(false)
    const after = projectRounds({ blocks, visibleBlocks: blocks, phase: 'working' })
    expect(after.answerStarted).toBe(true)
    expect(after.headOpen).toBe(false)
    expect(surfaceOf(after).delivered).toBe(true)
    expect(surfaceOf(after).slotVisible).toBe(true)
    expect(surfaceOf(after).key).toBe(surfaceOf(before).key)
  })

  it('1. produceret men ikke leveret: arbejdsartefakt i arbejdsrunden, selv når den ankommer efter sidste kald', () => {
    const s = surfaceOf(projectRounds({ blocks: [work, surface(), answer], phase: 'settled' }))
    expect(s.delivered).toBe(false)
    expect(s.artifactStatus).toBe('produced')
    expect(s.slotVisible).toBe(false)
  })

  it('2. autoritativt leveret før første svartekst: del af svaret, og folden udløses når den er synlig', () => {
    const blocks = [work, surface({ delivery: 'terminal' }), answer]
    const p = projectRounds({ blocks, phase: 'working' })
    expect(surfaceOf(p).delivered).toBe(true)
    expect(surfaceOf(p).slotVisible).toBe(true)
    expect(p.boundaryIndex).toBe(1)
    expect(p.answerStarted).toBe(true)
    expect(p.headOpen).toBe(false)
    // Ikke synlig endnu (pacerens frontier) → ingen fold.
    const hidden = projectRounds({ blocks, visibleBlocks: [work], phase: 'working' })
    expect(hidden.answerStarted).toBe(false)
    expect(hidden.headOpen).toBe(true)
  })

  it('2b. leveret flade bevares på serverens placering efter svaret, også i en afsluttet tur', () => {
    const p = projectRounds({ blocks: [work, answer, surface()], phase: 'settled' })
    expect(surfaceOf(p).delivered).toBe(true)
  })

  it('3. afbrudt/fejlet før levering: arbejdsartefakt med korrekt status, aldrig en falsk leverance', () => {
    const cancelled = surfaceOf(projectRounds({ blocks: [work, surface()], phase: 'cancelled' }))
    const failed = surfaceOf(projectRounds({ blocks: [work, surface()], phase: 'failed' }))
    expect([cancelled.delivered, cancelled.artifactStatus]).toEqual([false, 'interrupted'])
    expect([failed.delivered, failed.artifactStatus]).toEqual([false, 'failed'])
  })

  it('identiske metadata giver identisk placering uanset om fladen står før eller efter første tekst', () => {
    const before = surfaceOf(projectRounds({ blocks: [work, surface(), answer], phase: 'settled' }))
    const after = surfaceOf(projectRounds({ blocks: [work, surface(), tool(1), answer], phase: 'settled' }))
    expect(before.delivered).toBe(after.delivered)
  })

  it('bevarer en flades identitet når en forudgående blok kommer til ved reconcile', () => {
    const flade = surface({ attachment_id: 'generated-42', delivery: 'published' })
    const before = surfaceOf(projectRounds({ blocks: [work, flade, answer], phase: 'working' }))
    const after = surfaceOf(projectRounds({ blocks: [work, tool(1), flade, answer], phase: 'settled' }))
    expect(after.key).toBe(before.key)
  })

  it('en tur uden arbejde: en flade hører til det direkte svar', () => {
    const p = projectRounds({ blocks: [surface(), text('Her', { phase: 'final_answer' })], phase: 'settled' })
    expect(surfaceOf(p).delivered).toBe(true)
  })
})

describe('roundPresentation — blokkens semantik kommer fra runtime, ikke fra placeringen', () => {
  const kald = (id: string): ContentBlock => ({ type: 'tool_use', id, name: 'bash', input: {} }) as ContentBlock
  const tekst = (t: string, phase?: 'commentary' | 'final_answer'): ContentBlock =>
    (phase ? { type: 'text', text: t, phase } : { type: 'text', text: t }) as ContentBlock
  const roller = (blocks: ContentBlock[], phase: 'working' | 'settled' = 'settled') =>
    projectRounds({ blocks, phase }).nodes.filter(n => n.kind === 'answer' || n.kind === 'synthesis').map(n => n.kind)

  it('et slutsvar med phase=final_answer bliver aldrig arbejde, heller ikke når en ny runde kommer efter', () => {
    const foer = [kald('t1'), tekst('Svaret', 'final_answer')]
    expect(roller(foer)).toEqual(['answer'])
    expect(roller([...foer, kald('t2')])).toEqual(['answer'])
  })
  it('phase=commentary er arbejde uanset hvor den står', () => {
    expect(roller([kald('t1'), tekst('Jeg tjekker det.', 'commentary')], 'working')).toEqual(['synthesis'])
  })
  it('før grænsen er commentary arbejde; efter den deklarerede grænse er al tekst svar (grænsen flytter sig aldrig)', () => {
    expect(roller([kald('t1'), tekst('a', 'commentary'), kald('t2'), tekst('S', 'final_answer'), kald('t3'), tekst('m', 'commentary')]))
      .toEqual(['synthesis', 'answer', 'answer'])
  })
  it('en kaldfri tur uden stempel er rent svar, også live', () => {
    expect(roller([tekst('Hej')], 'working')).toEqual(['answer'])
  })
  it('en afsluttet tur helt uden stempel får grænsen fra sin afslutning', () => {
    expect(roller([kald('t1'), tekst('Svaret')])).toEqual(['answer'])
  })
  it('en live tur uden stempel gætter ikke et svar', () => {
    expect(roller([kald('t1'), tekst('Måske')], 'working')).toEqual(['synthesis'])
  })
})

describe('roundPresentation — synlig autoritativ leverance', () => {
  it('lukker ikke hovedet for et synligt arbejdsartefakt bag et endnu usynligt svar', () => {
    const blocks: ContentBlock[] = [
      tool(0),
      text('Leveret svar', { phase: 'final_answer', code_answer_start: true }),
      { type: 'file', filename: 'arbejde.txt', mime_type: 'text/plain' },
    ]
    const visible: ContentBlock[] = [blocks[0]!, { ...blocks[1]!, text: '' } as ContentBlock, blocks[2]!]
    const projection = projectRounds({ blocks, visibleBlocks: visible, phase: 'working' })
    expect(projection.answerStarted).toBe(false)
    expect(projection.headOpen).toBe(true)
  })
})

it('uses author order for late PNGs, replay and persisted server composition', async () => {
  const { foldToolResults } = await import('./foldToolResults')
  const pic = (id: string) => ({ type: 'image', kilde: 'generated', attachment_id: id,
    tool_use_id: 'call-' + id, mime_type: 'image/png', delivery: 'published' } as const)
  const answer = text('før⟦flade:a⟧midt⟦flade:b⟧efter⟦flade:a⟧', { code_answer_start: true })
  const live = [answer, pic('b'), pic('a'), pic('b')]
  const saved = foldToolResults(['før', pic('a'), 'midt', pic('b'), 'efter'].map(x =>
    ({ ...(typeof x === 'string' ? { type: 'text', text: x } : x), delivery: 'terminal' })))
  for (const [source, done] of [[live, false], [live, true], [saved, true]] as const) {
    const placed = placePublishedSurfaces(source, source, done)
    expect(placed.visible.map(b => b.type === 'text' ? b.text : b.type === 'image' && b.attachment_id))
      .toEqual(['før', 'a', 'midt', 'b', 'efter'])
  }
})

it('reveals only the published image at the paced marker even if the image arrived later', () => {
  const img = (id: string): ContentBlock => ({ type: 'image', kilde: 'generated', delivery: 'published',
    filename: id + '.png', mime_type: 'image/png', attachment_id: id })
  const before = 'Før⟦flade:a⟧'
  const source = [text(before + 'Midt⟦flade:b⟧Efter', { code_answer_start: true }), img('b'), img('a'), tool(1)]
  const partial = placePublishedSurfaces(source, [text(before, { code_answer_start: true })], false)
  expect(partial.visible[1]).toMatchObject({ type: 'image', attachment_id: 'a', delivery: 'terminal' })
  expect(partial.visible[3]).toBeUndefined()
  expect(partial.visible.find(b => b?.type === 'tool_use')).toBeUndefined()
})
