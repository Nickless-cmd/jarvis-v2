import { initialStreamState, streamReducer, visibleStreamBlocks, type StreamState } from './streamReducer'
import { denseBlocks } from './blockHelpers'
import { medOprindeligtIndeks } from './renderAck'
import type { ContentBlock } from './sseProtocol'

it('accumulates streamed text', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'message_start',
    message: {
      id: 'm1',
      model: 'deepseek',
      provider: 'ollama',
      lane: 'primary',
      session_id: 's1',
      usage: { input_tokens: 3, output_tokens: 0 }
    }
  })

  state = streamReducer(state, {
    type: 'content_block_start',
    index: 0,
    content_block: { type: 'text', text: '' }
  })

  state = streamReducer(state, {
    type: 'content_block_delta',
    index: 0,
    delta: { type: 'text_delta', text: 'Hej' }
  })

  expect(state.blocks).toEqual([{ type: 'text', text: 'Hej' }])
  expect(state.status).toBe('working')
})

it('viser uafklaret syntese løbende og skifter til bekræftet tekst uden dublet', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'message_start',
    message: { id: 'r1', model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } }
  })
  const system = (kind: string, payload: Record<string, unknown>) =>
    ({ type: 'system_event' as const, kind, payload })
  state = streamReducer(state, system('provisional_text_delta', { run_id: 'r1', delta: 'Første ' }))
  expect(streamReducer(state, system('provisional_text_delta', { run_id: 'old', delta: 'forkert' })).provisionalText).toBe('Første ')
  state = streamReducer(state, system('provisional_text_delta', { run_id: 'r1', delta: 'syntese' }))
  expect(visibleStreamBlocks(state)).toEqual([{ type: 'text', text: 'Første syntese', oprindeligBlokIndeks: -1 }])
  state = streamReducer(state, { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } })
  state = streamReducer(state, { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Første syntese' } })
  expect(visibleStreamBlocks(state)).toEqual([{ type: 'text', text: 'Første syntese', oprindeligBlokIndeks: -1 }])
  state = streamReducer(state, system('provisional_text_commit', { run_id: 'r1' }))
  expect(visibleStreamBlocks(state)).toEqual([{ type: 'text', text: 'Første syntese', oprindeligBlokIndeks: 0 }])
  state = streamReducer(state, system('provisional_text_delta', { run_id: 'r1', delta: 'Slutsvar' }))
  state = streamReducer(state, system('final_answer_start', { run_id: 'r1' }))
  state = streamReducer(state, { type: 'content_block_start', index: 1, content_block: { type: 'text', text: '' } })
  state = streamReducer(state, { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'Slutsvar' } })
  expect(visibleStreamBlocks(state)).toEqual([
    { type: 'text', text: 'Første syntese', oprindeligBlokIndeks: 0 },
    { type: 'text', text: 'Slutsvar', oprindeligBlokIndeks: -1 },
  ])
  state = streamReducer(state, { type: 'message_stop' })
  expect(visibleStreamBlocks(state)).toEqual([
    { type: 'text', text: 'Første syntese', oprindeligBlokIndeks: 0 },
    { type: 'text', text: 'Slutsvar', oprindeligBlokIndeks: 1 },
  ])
})

it('afgør tidlig tekst uden at folde turen før fasen er kendt', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'message_start',
    message: { id: 'r1', model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
  })
  state = streamReducer(state, {
    type: 'content_block_start', index: 0,
    content_block: { type: 'text', text: '' },
  })
  state = streamReducer(state, {
    type: 'content_block_delta', index: 0,
    delta: { type: 'text_delta', text: 'God idé — jeg undersøger det.' },
  })
  expect(state.finalAnswerStarted).toBe(false)

  const commentary = streamReducer(state, {
    type: 'system_event', kind: 'text_phase_update',
    payload: { run_id: 'r1', index: 0, phase: 'commentary' },
  })
  expect(commentary.blocks[0]).toEqual({
    type: 'text', text: 'God idé — jeg undersøger det.', phase: 'commentary',
  })
  expect(commentary.finalAnswerStarted).toBe(false)

  const final = streamReducer(state, {
    type: 'system_event', kind: 'text_phase_update',
    payload: { run_id: 'r1', index: 0, phase: 'final_answer' },
  })
  expect(final.finalAnswerStarted).toBe(true)
})

it('viser fortsatte synteser når ring-bufferen har mistet message_start og tekstblokkens start', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'system_event', kind: 'relay_gap', payload: { resume_idx: 256 },
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'provisional_text_delta',
    payload: { run_id: 'r1', delta: 'Live syntese' },
  })
  expect(state.status).toBe('working')
  expect(denseBlocks(visibleStreamBlocks(state))).toEqual([{ type: 'text', text: 'Live syntese', oprindeligBlokIndeks: -1 }])

  // Den bekræftede delta kommer, men dens content_block_start lå før ring-gappet.
  state = streamReducer(state, {
    type: 'content_block_delta', index: 7, delta: { type: 'text_delta', text: 'Live syntese' },
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'provisional_text_commit', payload: { run_id: 'r1' },
  })
  expect(denseBlocks(visibleStreamBlocks(state))).toEqual([{ type: 'text', text: 'Live syntese', oprindeligBlokIndeks: 7 }])

  state = streamReducer(state, {
    type: 'system_event', kind: 'provisional_text_delta',
    payload: { run_id: 'r1', delta: 'Næste syntese' },
  })
  expect(denseBlocks(visibleStreamBlocks(state))).toEqual([
    { type: 'text', text: 'Live syntese', oprindeligBlokIndeks: 7 },
    { type: 'text', text: 'Næste syntese', oprindeligBlokIndeks: -1 },
  ])
})

it('relay_gap: foreløbig fence kvitterer aldrig blok 0 før commit, blok 7 efter', () => {
  // Codex-genreview 27/12: reduceren kender indeks 7, men den viste liste
  // stemplede den syntetiske foreløbige blok som 0, så en mount kunne
  // kvittere blok 0's tilbud for blok 7's flade.
  const fence = '```jarvis-ui\n{"type":"callout","text":"hej"}\n```'
  let state = streamReducer(initialStreamState(), {
    type: 'system_event', kind: 'relay_gap', payload: { resume_idx: 256 },
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'provisional_text_delta',
    payload: { run_id: 'r1', delta: fence },
  })
  state = streamReducer(state, {
    type: 'content_block_delta', index: 7, delta: { type: 'text_delta', text: fence },
  })
  expect(state.provisionalMissingBlockIndex).toBe(7)
  // Præcis ChatScreens sammensætning: projektion først, stempel bagefter.
  const foerCommit = medOprindeligtIndeks(visibleStreamBlocks(state))
  expect(foerCommit).toHaveLength(1)
  expect(foerCommit[0]!.oprindeligBlokIndeks).toBe(-1)
  expect(foerCommit[0]!.oprindeligBlokIndeks).not.toBe(0)

  state = streamReducer(state, {
    type: 'system_event', kind: 'provisional_text_commit', payload: { run_id: 'r1' },
  })
  const efterCommit = medOprindeligtIndeks(denseBlocks(visibleStreamBlocks(state)))
  expect(efterCommit).toHaveLength(1)
  expect(efterCommit[0]!.oprindeligBlokIndeks).toBe(7)
})

it('sparse blokke beholder deres oprindelige indeks gennem projektionen', () => {
  const blocks: ContentBlock[] = []
  blocks[2] = { type: 'text', text: 'to' }
  blocks[7] = { type: 'text', text: 'syv' }
  const state: StreamState = { ...initialStreamState(), status: 'working', blocks }
  const viste = medOprindeligtIndeks(denseBlocks(visibleStreamBlocks(state)))
  expect(viste.map(b => b.oprindeligBlokIndeks)).toEqual([2, 7])
})

it('beholder det afsluttende svar når tekstblokkens start mangler efter relay-gap', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'system_event', kind: 'provisional_text_delta',
    payload: { run_id: 'r1', delta: 'Afsluttende svar' },
  })
  state = streamReducer(state, {
    type: 'content_block_delta', index: 9,
    delta: { type: 'text_delta', text: 'Afsluttende svar' },
  })
  state = streamReducer(state, { type: 'message_stop' })
  expect(denseBlocks(visibleStreamBlocks(state))).toEqual([{ type: 'text', text: 'Afsluttende svar', oprindeligBlokIndeks: 9 }])
})

it('captures run id from system event', () => {
  const state = streamReducer(initialStreamState(), {
    type: 'system_event',
    kind: 'run',
    payload: { run_id: 'visible-1' }
  })

  expect(state.activeRunId).toBe('visible-1')
})

it('reducerer additive research-events til separat UI-state', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'system_event', kind: 'research_started',
    payload: { research_run_id: 'research-1', tier: 'orchestrated' }
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'research_plan',
    payload: { tasks: [{}, {}, {}] }
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'research_progress',
    payload: { phase: 'researching', completed_tasks: 2, total_tasks: 3, sources: 4 }
  })
  expect(state.research).toMatchObject({
    runId: 'research-1', tier: 'orchestrated', phase: 'researching',
    completedTasks: 2, totalTasks: 3, sources: 4,
  })
})

it('bevarer research-resultatet til næste message_start', () => {
  let state = streamReducer(initialStreamState(), {
    type: 'system_event', kind: 'research_started',
    payload: { research_run_id: 'r1', tier: 'inline' }
  })
  state = streamReducer(state, {
    type: 'system_event', kind: 'research_completed',
    payload: { quality: 'passed', sources: 5 }
  })
  state = streamReducer(state, { type: 'message_stop' })
  expect(state.research).toMatchObject({ phase: 'completed', quality: 'passed', sources: 5 })
})

// Regression (samme bug som desk, sort skærm): en tool_result-content-blok må
// ALDRIG efterlade et undefined-hul i blocks, og konsumenter må ikke crashe når
// arrayet ER sparsomt.
describe('tool_result content-block (hole-safety)', () => {
  function withToolUse(): StreamState {
    let s = streamReducer(initialStreamState(), {
      type: 'message_start',
      message: {
        id: 'm1', model: 'deepseek', provider: 'ollama', lane: 'primary',
        session_id: 's1', usage: { input_tokens: 1, output_tokens: 0 }
      }
    })
    s = streamReducer(s, {
      type: 'content_block_start', index: 0,
      content_block: { type: 'tool_use', id: 'tu-1', name: 'bash', input: {} }
    })
    return s
  }

  it('folds tool_result onto its tool_use by tool_use_id (no new index)', () => {
    let s = withToolUse()
    s = streamReducer(s, {
      type: 'content_block_start', index: 1,
      content_block: { type: 'tool_result', tool_use_id: 'tu-1', status: 'ok', content: 'done!' }
    })
    // Ét block (foldet), IKKE et hul på index 1.
    expect(s.blocks.length).toBe(1)
    const b = s.blocks[0]
    expect(b?.type).toBe('tool_use')
    if (b && b.type === 'tool_use') {
      expect(b.status).toBe('done')
      expect(b.result).toBe('done!')
    }
  })

  it('marks tool_use status=error when tool_result is_error', () => {
    let s = withToolUse()
    s = streamReducer(s, {
      type: 'content_block_start', index: 1,
      content_block: { type: 'tool_result', tool_use_id: 'tu-1', is_error: true, content: 'boom' }
    })
    const b = s.blocks[0]
    if (b && b.type === 'tool_use') expect(b.status).toBe('error')
  })

  it('does NOT create an undefined hole; a later text block stays dense-safe', () => {
    let s = withToolUse()
    // tool_result på index 1 folder ind (fylder ikke index 1)…
    s = streamReducer(s, {
      type: 'content_block_start', index: 1,
      content_block: { type: 'tool_result', tool_use_id: 'tu-1', status: 'ok', content: 'x' }
    })
    // …og en efterfølgende tekst-blok lander på index 2 → hul på index 1.
    s = streamReducer(s, {
      type: 'content_block_start', index: 2,
      content_block: { type: 'text', text: 'efter' }
    })
    // Der ER et hul i det rå array (index-alignment bevaret)…
    expect(s.blocks[1]).toBeUndefined()
    // …men denseBlocks + .map crasher ALDRIG på block.type.
    expect(() =>
      denseBlocks(s.blocks).map((block: ContentBlock) => (block.type === 'text' ? block.text : ''))
    ).not.toThrow()
    expect(denseBlocks(s.blocks).map((b: ContentBlock) => b.type)).toEqual(['tool_use', 'text'])
  })

  it('ignores tool_result whose tool_use_id has no match (no throw, no hole)', () => {
    let s = withToolUse()
    s = streamReducer(s, {
      type: 'content_block_start', index: 1,
      content_block: { type: 'tool_result', tool_use_id: 'nope', status: 'ok', content: 'y' }
    })
    expect(s.blocks.length).toBe(1)
    expect(s.blocks[0]?.type).toBe('tool_use')
  })
})

// ── vaerktoejer der KOERER staar INLINE i traaden ────────────────────────

const workingStep = (o: Record<string, unknown>) => ({
  type: 'system_event' as const, kind: 'working_step' as const,
  payload: { action: 'bash', detail: 'bash: npm test', step: 1, status: 'running', ...o },
})

/** De foreloebige blokke — dem der staar mens vaerktoejet koerer. */
const foreloebige = (s: ReturnType<typeof initialStreamState>) =>
  s.blocks.filter((b) => b && b.type === 'tool_use' && b.foreloebig)

it('et annonceret vaerktoej staar i TRAADEN med det samme', () => {
  // Bjoern: «i stedet for at bruge dem der er inline i chatview». Det er de
  // SAMME raekker MessageList tegner for faerdige vaerktoejer - de skal bare
  // findes fra annonceringen.
  const s = streamReducer(initialStreamState(), workingStep({}) as never)
  const b = foreloebige(s)[0]
  expect(b && b.type === 'tool_use' && b.name).toBe('bash')
  expect(b && b.type === 'tool_use' && b.status).toBe('running')
})

/**
 * DRIFTENS RAEKKEFOELGE, maalt 28/9-2026 paa telefonen.
 *
 * `visible_runs_sse_v2._emit_tool_use_start` laegger `content_block_start` +
 * argumenterne paa koeen og sender FOERST DEREFTER `system_event(working_step)`
 * for det SAMME kald. Den rigtige blok kommer altsaa altid foerst.
 *
 * Foer denne rettelse blev den foreloebige blok alligevel bygget — og den
 * havde `input: {}` og `partialJson: ''`. To blokke for samme kald, og
 * `buildStreamingRows` beholder den SIDSTE venteflade: den tomme. Paa skaermen
 * stod `analyze_image`-animationen derfor uden navn og uden billede, mens den
 * blok der faktisk bar `image_path` blev smidt vaek.
 */
it('serverens EGEN blok kom foerst — saa bygges der ingen foreloebig oveni', () => {
  let s = initialStreamState()
  s = streamReducer(s, {
    type: 'content_block_start', index: 0,
    content_block: { type: 'tool_use', id: 'call_01', name: 'analyze_image', input: {} },
  } as never)
  s = streamReducer(s, {
    type: 'content_block_delta', index: 0,
    delta: { type: 'input_json_delta', partial_json: '{"image_path":"/x/k.png"}' },
  } as never)
  s = streamReducer(s, workingStep({ action: 'analyze_image', step: 3 }) as never)

  expect(foreloebige(s)).toHaveLength(0)
  const kald = s.blocks.filter((b) => b && b.type === 'tool_use')
  expect(kald).toHaveLength(1)
  expect(kald[0] && kald[0].type === 'tool_use' && kald[0].partialJson)
    .toBe('{"image_path":"/x/k.png"}')
})

it('er der INGEN rigtig blok endnu, staar den foreloebige stadig', () => {
  const s = streamReducer(initialStreamState(), workingStep({ action: 'analyze_image', step: 3 }) as never)
  expect(foreloebige(s)).toHaveLength(1)
})

it('et FAERDIGT kald spaerrer ikke for naeste annoncering af samme vaerktoej', () => {
  let s = initialStreamState()
  s = streamReducer(s, {
    type: 'content_block_start', index: 0,
    content_block: { type: 'tool_use', id: 'call_01', name: 'bash', input: {} },
  } as never)
  s = streamReducer(s, {
    type: 'content_block_start', index: 1,
    content_block: { type: 'tool_result', tool_use_id: 'call_01', status: 'ok', content: 'ok' },
  } as never)
  s = streamReducer(s, workingStep({ action: 'bash', step: 2 }) as never)
  expect(foreloebige(s)).toHaveLength(1)
})

it('«Taenker videre · runde N» er IKKE et vaerktoej', () => {
  // DEN FEJL: `working_step` bruges ogsaa til livstegn med action="thinking".
  // De faar aldrig en rigtig blok der kan rydde dem - ti runder blev til ti
  // raekker. Min mutationstest fangede det ikke, fordi jeg kun proevede med
  // et rigtigt vaerktoejsnavn.
  let s = initialStreamState()
  for (let r = 2; r <= 10; r++) {
    s = streamReducer(s, workingStep({
      action: 'thinking', detail: `Tænker videre · runde ${r}`, step: r,
    }) as never)
  }
  expect(foreloebige(s)).toHaveLength(0)
  expect(s.workingStep).toBeNull()
})

/**
 * BLINKET — Bjørn 30/9-2026: «Den vises og forsvinder random under streamen.
 * Meningen er den skal vises hele tiden under streamen og væk når streamen
 * ender.»
 *
 * Det var ikke random. Serveren sender et livstegn mellem HVERT
 * værktøjskald (`visible_runs.py:2866` — «Tænker videre · runde N»), og
 * reducer'en tømte `workingStep` på hvert af dem. Arbejdslinjen blinkede af
 * og på for hver runde.
 *
 * Testen ovenfor fangede det ikke: den starter fra TOM state, så der er intet
 * at rydde. Denne starter fra en SAT linje — det er den forskel der gør
 * blinket synligt.
 */
it('et livstegn midt i streamen rydder IKKE den linje der staar', () => {
  let s = streamReducer(initialStreamState(), workingStep({
    action: 'read_file', step: 1, detail: 'Læser fil: a.py',
  }) as never)
  expect(s.workingStep).toBe('Læser fil: a.py')

  s = streamReducer(s, workingStep({
    action: 'thinking', detail: 'Tænker videre · runde 2', step: 2,
  }) as never)

  expect(s.workingStep).toBe('Læser fil: a.py')
  expect(s.workingAction).toBe('read_file')
})

it('en NY koersel rydder den forrige turs linje', () => {
  // Modstykket: uden dette ville den forrige turs sidste linje kort stå ved en
  // ny turs start, netop fordi livstegnene ikke længere rydder den.
  let s = streamReducer(initialStreamState(), workingStep({
    action: 'read_file', step: 1, detail: 'Læser fil: a.py',
  }) as never)
  s = streamReducer(s, {
    type: 'message_start',
    message: {
      id: 'run-2', model: 'm', provider: 'p', lane: 'l',
      usage: { input_tokens: 1, output_tokens: 0 },
    },
  } as never)
  expect(s.workingStep).toBeNull()
  expect(s.workingAction).toBeNull()
})

it('serverens eget flag vinder over navne-gaettet', () => {
  const s = streamReducer(initialStreamState(), workingStep({
    action: 'thinking', er_vaerktoej: true, step: 1,
  }) as never)
  expect(foreloebige(s)).toHaveLength(1)
})

it('et flag der siger NEJ holder raekken vaek, selv med et vaerktoejsnavn', () => {
  const s = streamReducer(initialStreamState(), workingStep({
    action: 'bash', er_vaerktoej: false, step: 1,
  }) as never)
  expect(foreloebige(s)).toHaveLength(0)
})

it('et BLOKERET skridt bliver ikke en raekke', () => {
  const s = streamReducer(initialStreamState(), workingStep({ status: 'blocked' }) as never)
  expect(foreloebige(s)).toHaveLength(0)
  expect(s.workingStep).toBe('bash: npm test')
})

it('SAMME skridt annonceret igen laegger ikke en raekke til', () => {
  let s = streamReducer(initialStreamState(), workingStep({}) as never)
  s = streamReducer(s, workingStep({}) as never)
  expect(foreloebige(s)).toHaveLength(1)
})

it('den RIGTIGE blok erstatter den foreloebige — ikke to raekker', () => {
  let s = streamReducer(initialStreamState(), workingStep({}) as never)
  s = streamReducer(s, {
    type: 'content_block_start', index: 5,
    content_block: { type: 'tool_use', id: 'bash-1', name: 'bash', input: {} },
  } as never)
  expect(foreloebige(s)).toHaveLength(0)
  const rigtige = s.blocks.filter((b) => b && b.type === 'tool_use')
  expect(rigtige).toHaveLength(1)
  expect(rigtige[0] && rigtige[0].type === 'tool_use' && rigtige[0].id).toBe('bash-1')
})

it('et ANDET vaerktoejs raekke roeres ikke', () => {
  let s = streamReducer(initialStreamState(), workingStep({}) as never)
  s = streamReducer(s, workingStep({ action: 'read_file', step: 2, detail: 'læser a.py' }) as never)
  s = streamReducer(s, {
    type: 'content_block_start', index: 5,
    content_block: { type: 'tool_use', id: 'bash-1', name: 'bash', input: {} },
  } as never)
  expect(foreloebige(s).map((b) => b && b.type === 'tool_use' && b.name)).toEqual(['read_file'])
})

it('message_stop rydder foreloebige der aldrig blev til noget', () => {
  let s = streamReducer(initialStreamState(), workingStep({}) as never)
  s = streamReducer(s, { type: 'message_stop' } as never)
  expect(foreloebige(s)).toHaveLength(0)
  expect(s.status).toBe('done')
})

// ── serverens system_event-faldback ────────────────────────────────────────

const sysResultat = (o: Record<string, unknown>) => ({
  type: 'system_event' as const, kind: 'tool_result' as const,
  payload: { tool_use_id: 'b1', tool: 'bash', status: 'ok', result: 'ok', ...o },
})
const ægteKald = (id = 'b1', navn = 'bash', index = 0) => ({
  type: 'content_block_start' as const, index,
  content_block: { type: 'tool_use' as const, id, name: navn, input: {} },
})

it('system_event ALENE afslutter kaldet', () => {
  // Serveren sender udfaldet BAADE som system_event (altid) og som
  // content-blok (bag et flag). Reduceren foldede kun blokken - var flaget
  // slukket, stod raekken og koerte for evigt.
  let s = streamReducer(initialStreamState(), ægteKald() as never)
  s = streamReducer(s, sysResultat({}) as never)
  const b = s.blocks[0]
  expect(b && b.type === 'tool_use' && b.status).toBe('done')
  expect(b && b.type === 'tool_use' && b.result).toBe('ok')
})

it('en FEJL foldes som fejl', () => {
  let s = streamReducer(initialStreamState(), ægteKald() as never)
  s = streamReducer(s, sysResultat({ status: 'denied', result: 'afvist' }) as never)
  const b = s.blocks[0]
  expect(b && b.type === 'tool_use' && b.status).toBe('error')
})

it('en FORELOEBIG raekke ryddes af system_event — paa NAVN', () => {
  // Den har intet id fra serveren. Uden navne-matchet ville den blive
  // staaende og koere mens resultatet allerede var kommet.
  let s = streamReducer(initialStreamState(), workingStep({}) as never)
  s = streamReducer(s, sysResultat({ tool_use_id: 'noget-andet' }) as never)
  expect(foreloebige(s)).toHaveLength(0)
})

it('foldningen er IDEMPOTENT — begge veje giver det samme', () => {
  let s = streamReducer(initialStreamState(), ægteKald() as never)
  s = streamReducer(s, sysResultat({}) as never)
  s = streamReducer(s, {
    type: 'content_block_start', index: 1,
    content_block: { type: 'tool_result', tool_use_id: 'b1', status: 'ok', content: 'ok' },
  } as never)
  const b = s.blocks[0]
  expect(b && b.type === 'tool_use' && b.status).toBe('done')
})

it('et resultat for et UKENDT kald aendrer ingenting', () => {
  const s0 = streamReducer(initialStreamState(), ægteKald() as never)
  const s1 = streamReducer(s0, sysResultat({ tool_use_id: 'x', tool: 'ukendt' }) as never)
  expect(s1).toBe(s0)
})

// ─────────────────────────────────────────────────────────────────────────
// Runde-etiketten (14/9-2026)
//
// «Rettede fejl i login» — hvad runden UDRETTEDE, skrevet af en lille lokal
// model på serveren. Den mekaniske linje («Kørte en kommando og redigerede
// 2 filer +12 −4») siger hvad der SKETE og bliver stående UNDER etiketten.
//
// Etiketten bærer `tool_use_ids` og hæfter sig på DEM — ikke på en plads i
// strømmen. Det er samme greb som Claude Codes `preceding_tool_use_ids`: en
// etiket der kommer sent, eller en tråd der genopbygges i en anden rækkefølge,
// ville ellers sætte sig over de forkerte kald.
// ─────────────────────────────────────────────────────────────────────────

describe('tool_round_label', () => {
  it('gemmer etiketten under sine tool-id-er', () => {
    const s = streamReducer(initialStreamState(), {
      type: 'tool_round_label', run_id: 'r', round: 1,
      etiket: 'Rettede fejl i login', tool_use_ids: ['t1', 't2']
    } as never)
    expect(s.rundeEtiketter?.t1).toBe('Rettede fejl i login')
    expect(s.rundeEtiketter?.t2).toBe('Rettede fejl i login')
  })

  it('en etiket UDEN id-er gemmes ikke', () => {
    // Uden id-er er der intet at hæfte den på, og en etiket der svæver ville
    // sætte sig over det forkerte.
    const s = streamReducer(initialStreamState(), {
      type: 'tool_round_label', run_id: 'r', round: 1,
      etiket: 'Noget', tool_use_ids: []
    } as never)
    expect(s.rundeEtiketter ?? {}).toEqual({})
  })

  it('en TOM etiket gemmes ikke', () => {
    const s = streamReducer(initialStreamState(), {
      type: 'tool_round_label', run_id: 'r', round: 1,
      etiket: '   ', tool_use_ids: ['t1']
    } as never)
    expect(s.rundeEtiketter ?? {}).toEqual({})
  })

  it('flere runder lever side om side', () => {
    let s = streamReducer(initialStreamState(), {
      type: 'tool_round_label', run_id: 'r', round: 1,
      etiket: 'Læste config.json', tool_use_ids: ['a']
    } as never)
    s = streamReducer(s, {
      type: 'tool_round_label', run_id: 'r', round: 2,
      etiket: 'Kørte fejlende tests', tool_use_ids: ['b']
    } as never)
    expect(s.rundeEtiketter?.a).toBe('Læste config.json')
    expect(s.rundeEtiketter?.b).toBe('Kørte fejlende tests')
  })

  it('roerer ikke blokkene', () => {
    // Etiketten er en overskrift. Ændrede den strømmen, kunne en sen etiket
    // flytte rundt på det der allerede står på skærmen.
    const foer = streamReducer(initialStreamState(), { type: 'content_block_start', index: 0,
      content_block: { type: 'text', text: 'hej' } } as never)
    const efter = streamReducer(foer, {
      type: 'tool_round_label', run_id: 'r', round: 1,
      etiket: 'x', tool_use_ids: ['t1']
    } as never)
    expect(efter.blocks).toEqual(foer.blocks)
    expect(efter.status).toBe(foer.status)
  })
})

// ─────────────────────────────────────────────────────────────────────────
// Etiketten kommer som system_event (14/9-2026, maalt i produktion)
//
// Serveren sender `event: tool_round_label`, men SSE-v2 oversaetter den gamle
// stroem og pakker UKENDTE event-navne som `system_event` med
// `kind = event_name`. Reducerens `case 'tool_round_label'` fyrede derfor
// aldrig — Bjoern saa ingen etiketter paa en telefon der HAVDE den nye klient.
//
// Samme v1/v2-asymmetri som gjorde at `retry` virkede i desk og ikke paa
// mobilen. Begge former haandteres nu: den direkte for v1, og den indpakkede
// for v2.
// ─────────────────────────────────────────────────────────────────────────

describe('tool_round_label via system_event (SSE-v2)', () => {
  it('den INDPAKKEDE form gemmes ogsaa', () => {
    const s = streamReducer(initialStreamState(), {
      type: 'system_event',
      kind: 'tool_round_label',
      payload: { run_id: 'r', round: 1, etiket: 'Rettede fejl i login', tool_use_ids: ['t1'] }
    } as never)
    expect(s.rundeEtiketter?.t1).toBe('Rettede fejl i login')
  })

  it('et andet system_event roerer ikke etiketterne', () => {
    const s = streamReducer(initialStreamState(), {
      type: 'system_event', kind: 'working_step', payload: { detail: 'x' }
    } as never)
    expect(s.rundeEtiketter ?? {}).toEqual({})
  })

  it('en indpakket etiket UDEN id-er kasseres ogsaa', () => {
    const s = streamReducer(initialStreamState(), {
      type: 'system_event', kind: 'tool_round_label',
      payload: { run_id: 'r', round: 1, etiket: 'Noget', tool_use_ids: [] }
    } as never)
    expect(s.rundeEtiketter ?? {}).toEqual({})
  })
})

describe('billedet i den levende stream (27/9-2026)', () => {
  // Indtil nu lagde billedværktøjet en note fra sig under turen, og blokken
  // blev først bygget når svaret blev gemt. Under kørslen var der intet at
  // tegne — animationen er sin egen komponent, billedet havde ingen blok.
  //
  // `src` var PÅKRÆVET i protokollen, så et billede der kun har en reference
  // kunne slet ikke udtrykkes. `MessageAttachments.tegnBillede` har kunnet
  // begge dele hele tiden: `b.src` hvis den er der, ellers `blokUrl(...)`.
  const start = (cb: Record<string, unknown>) =>
    streamReducer(initialStreamState(), {
      type: 'content_block_start', index: 0, content_block: cb,
    } as never)

  it('en LIVE-blok med data-URL lander paa sit index', () => {
    const s = start({
      type: 'image', src: 'data:image/png;base64,AAA', filename: 'k.png',
      tool_use_id: 'tu-1', kilde: 'generated',
    })
    expect(s.blocks[0]).toMatchObject({
      type: 'image', src: 'data:image/png;base64,AAA', tool_use_id: 'tu-1',
    })
  })

  it('en blok UDEN src beholder sin reference', () => {
    const s = start({
      type: 'image', attachment_id: 'att-77', filename: 'stor.png',
      mime_type: 'image/png', kilde: 'generated', tool_use_id: 'tu-2',
    })
    expect(s.blocks[0]).toMatchObject({ type: 'image', attachment_id: 'att-77' })
    expect((s.blocks[0] as { src?: string }).src).toBeUndefined()
  })

  it('tool_use_id foelger med — ankeret der gør at billedet ikke hopper', () => {
    const s = start({ type: 'image', src: 'data:image/png;base64,B', tool_use_id: 'tu-3' })
    expect((s.blocks[0] as { tool_use_id?: string }).tool_use_id).toBe('tu-3')
  })
})

// ── Udgivet fil/video i den levende strøm (7/10-2026) ─────────────────────
//
// Grenen fandtes ikke, og udsenderen sendte heller ikke blokken: en widget er
// `text/html` → typen `file`, og `_live_billedblokke` droppede alt der ikke
// var `image`. Fladen faldt derfor til jorden i den levende strøm og dukkede
// først op når tråden blev genindlæst fra `content_json`.
//
// Testen fanger BEGGE led: at typen findes i protokollen, og at reduceren
// lægger blokken på sit index med sin reference i behold.

describe('udgivet fil i den levende strøm (7/10-2026)', () => {
  const start = (cb: Record<string, unknown>) =>
    streamReducer(initialStreamState(), {
      type: 'content_block_start', index: 0, content_block: cb,
    } as never)

  it('en widget-blok (file + attachment_id + generated) lander i blocks', () => {
    const s = start({
      type: 'file', filename: 'widget-20261007T063003248515.html',
      mime_type: 'text/html', attachment_id: 'att-w1', kilde: 'generated',
    })
    expect(s.blocks[0]).toMatchObject({
      type: 'file', attachment_id: 'att-w1', kilde: 'generated',
    })
  })

  it('en widget-blok uden attachment_id er IKKE en widget — men blokken bevares', () => {
    const s = start({
      type: 'file', filename: 'rapport.pdf', mime_type: 'application/pdf',
      attachment_id: 'att-p1',
    })
    expect(s.blocks[0]).toMatchObject({ type: 'file', attachment_id: 'att-p1' })
  })

  it('en video-blok lander ogsaa — samme hul ramte den', () => {
    const s = start({
      type: 'video', filename: 'k.mp4', mime_type: 'video/mp4',
      attachment_id: 'att-v1', kilde: 'generated',
    })
    expect(s.blocks[0]).toMatchObject({ type: 'video', attachment_id: 'att-v1' })
  })
})

// ── Blinket: et tomt message_start-id maa ikke rydde blokke (1/10-2026) ────

describe('blinket', () => {
  const start = (id: string) => ({
    type: 'message_start',
    message: { id, model: 'm', provider: 'deepseek', lane: 'primary', session_id: 's',
               usage: { input_tokens: 0, output_tokens: 0 } },
  } as never)
  const tekst = [
    { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } },
    { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Hele svaret.' } },
  ] as never[]
  const runEvent = { type: 'system_event', kind: 'run', payload: { run_id: 'visible-abc' } } as never

  it('bevarer teksten naar replayets message_start har tomt id', () => {
    // Her ryddede mobilen UBETINGET foer 1/10: hvert message_start slettede
    // blokkene, saa et replay fjernede hele svaret og fyldte det ind igen.
    const s = [start(''), runEvent, ...tekst, start('')].reduce(streamReducer, initialStreamState())
    const synlig = s.blocks.filter(Boolean)
      .map((b) => (b && b.type === 'text' ? b.text : '')).join('')
    expect(synlig).toContain('Hele svaret.')
  })

  it('et AEGTE nyt run rydder stadig', () => {
    const s = [start('visible-et'), ...tekst, start('visible-to')]
      .reduce(streamReducer, initialStreamState())
    expect(s.blocks.filter(Boolean)).toHaveLength(0)
    expect(s.activeRunId).toBe('visible-to')
  })

  it('run-eventets id overlever et tomt message_start', () => {
    const s = [start(''), runEvent, start('')].reduce(streamReducer, initialStreamState())
    expect(s.activeRunId).toBe('visible-abc')
  })
})

// ── Arbejdsfasen er slut — `final_answer_start` (4/10-2026) ─────────────────
//
// Runde-linjens shimmer døde i hullet MELLEM to runder: sidste værktøjskald
// fik sit resultat, og så tænkte modellen på den næste i et par sekunder mens
// rækken stod død. Signalet der lukker hullet er serverens `final_answer_start`
// — «arbejdsfasen er slut», uafhængigt af hvilke blokke der lander.
// Desk fik det 3/10 (`RaekkeTranskript.tsx:341`); mobilens reducer havde
// hverken flaget eller grenen, så eventet faldt i `default` og gjorde intet.
describe('final_answer_start saetter arbejdsfasen til ende', () => {
  const start = (id: string) => ({
    type: 'message_start' as const,
    message: { id, model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } },
  })
  const system = (kind: string, payload: Record<string, unknown>) =>
    ({ type: 'system_event' as const, kind, payload })

  it('et friskt flag fra starten', () => {
    expect(initialStreamState().finalAnswerStarted).toBe(false)
  })

  it('saetter flaget naar run-id matcher', () => {
    const s = [start('r1'), system('final_answer_start', { run_id: 'r1' })]
      .reduce(streamReducer, initialStreamState())
    expect(s.finalAnswerStarted).toBe(true)
  })

  it('IGNORERER en forsinet start fra en tidligere koersel', () => {
    // Uden run-id-tjekket ville et replay af en gammel `final_answer_start`
    // slukke shimmeren i den koersel vi ser paa nu.
    const s = [start('r1'), system('final_answer_start', { run_id: 'old' })]
      .reduce(streamReducer, initialStreamState())
    expect(s.finalAnswerStarted).toBe(false)
  })

  it('et TOMT run-id taender ikke — vi kan ikke vide hvem den hoerer til', () => {
    const s = [start('r1'), system('final_answer_start', {})]
      .reduce(streamReducer, initialStreamState())
    expect(s.finalAnswerStarted).toBe(false)
  })

  it('en NY koersel nulstiller flaget', () => {
    const s = [start('r1'), system('final_answer_start', { run_id: 'r1' }), start('r2')]
      .reduce(streamReducer, initialStreamState())
    expect(s.finalAnswerStarted).toBe(false)
  })

  it('samme run beholder flaget — en genforbindelse midt i svaret', () => {
    // Ellers ville en reconnect taende shimmeren igen midt i slutsvaret.
    const s = [start('r1'), system('final_answer_start', { run_id: 'r1' }), start('r1')]
      .reduce(streamReducer, initialStreamState())
    expect(s.finalAnswerStarted).toBe(true)
  })

  it('en delta fra et NYT run nulstiller — naar den forrige koersel er slut', () => {
    // Mens streamen ER i gang ignoreres en fremmed delta HELT (grenen vender
    // tidligt om), saa flaget staar. Foerst efter `message_stop` genoptager et
    // nyt run — og dér skal flaget nulstilles sammen med blokkene, ellers stod
    // shimmeren slukket i en koersel der lige var begyndt.
    const s = [start('r1'), system('final_answer_start', { run_id: 'r1' }),
      { type: 'message_stop' as const },
      system('provisional_text_delta', { run_id: 'r2', delta: 'nyt' })]
      .reduce(streamReducer, initialStreamState())
    expect(s.activeRunId).toBe('r2')
    expect(s.finalAnswerStarted).toBe(false)
  })
})

// ─────────────────────────────────────────────────────────────────────────
// Turens ur (11/10-2026)
//
// Linjen skal vise HELE turens tid — ikke rundens. Uret kan derfor ikke bo i
// komponenten: arbejdslinjen remonteres når `workingStep` tømmes mellem to
// værktøjskald, og `useRef(Date.now())` starter så forfra hver gang. Start-
// tidspunktet hører til TUREN og skal overleve både en ny runde og en
// genforbindelse midt i streamen.
// ─────────────────────────────────────────────────────────────────────────
const turStart = (id: string) => ({
  type: 'message_start' as const,
  message: { id, model: 'm', provider: 'p', lane: 'primary', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } }
})

it('turens ur starter ved message_start', () => {
  const nu = jest.spyOn(Date, 'now').mockReturnValue(1_000_000)
  const s = streamReducer(initialStreamState(), turStart('run-1'))
  expect(s.turStart).toBe(1_000_000)
  nu.mockRestore()
})

it('en genforbindelse midt i turen nulstiller IKKE uret', () => {
  const nu = jest.spyOn(Date, 'now').mockReturnValue(1_000_000)
  const a = streamReducer(initialStreamState(), turStart('run-1'))
  nu.mockReturnValue(1_700_000)
  const b = streamReducer(a, turStart('run-1'))
  expect(b.turStart).toBe(1_000_000)
  nu.mockRestore()
})

it('et message_start UDEN run-id midt i turen nulstiller IKKE uret', () => {
  const nu = jest.spyOn(Date, 'now').mockReturnValue(1_000_000)
  const a = streamReducer(initialStreamState(), turStart('run-1'))
  nu.mockReturnValue(1_700_000)
  const b = streamReducer(a, turStart(''))
  expect(b.turStart).toBe(1_000_000)
  nu.mockRestore()
})

it('en NY tur får et NYT ur', () => {
  const nu = jest.spyOn(Date, 'now').mockReturnValue(1_000_000)
  let s = streamReducer(initialStreamState(), turStart('run-1'))
  s = streamReducer(s, { type: 'message_stop' })
  nu.mockReturnValue(1_500_000)
  s = streamReducer(s, turStart('run-2'))
  expect(s.turStart).toBe(1_500_000)
  nu.mockRestore()
})

describe('mediekald når en slutning', () => {
  const start = (id: string) => streamReducer(
    streamReducer(initialStreamState(), turStart('run-m')),
    { type: 'content_block_start', index: 0, content_block: { type: 'tool_use', id, name: 'generate_image', input: {} } } as never,
  )

  it('message_stop lukker et mediekald hvis resultat aldrig kom', () => {
    let s = start('m1')
    expect((s.blocks[0] as { status?: string }).status).toBe('running')
    s = streamReducer(s, { type: 'message_stop' })
    expect((s.blocks[0] as { status?: string }).status).not.toBe('running')
  })

  it('et fejlet mediekald (tool_result is_error) ender som error, ikke running', () => {
    let s = start('m2')
    s = streamReducer(s, {
      type: 'content_block_start', index: 1,
      content_block: { type: 'tool_result', tool_use_id: 'm2', is_error: true, content: 'fejl' },
    } as never)
    s = streamReducer(s, { type: 'message_stop' })
    expect((s.blocks[0] as { status?: string }).status).toBe('error')
  })

  it('message_stop overskriver ikke et allerede fejlet kald', () => {
    let s = start('m3')
    s = streamReducer(s, { type: 'system_event', kind: 'tool_result', payload: { tool_use_id: 'm3', status: 'error' } } as never)
    s = streamReducer(s, { type: 'message_stop' })
    expect((s.blocks[0] as { status?: string }).status).toBe('error')
  })
})

describe('snapshot-resync ved relay_gap og projection_omitted (44)', () => {
  it.each(['relay_gap', 'projection_omitted'] as const)('%s markerer resync og tæller op', (kind) => {
    const ev = { type: 'system_event', kind, payload: {} } as never
    const a = streamReducer(initialStreamState(), ev)
    expect(a.snapshotResync).toEqual({ kilde: kind, taeller: 1 })
    expect(streamReducer(a, ev).snapshotResync).toEqual({ kilde: kind, taeller: 2 })
  })
})

// ── serverens fremdriftsramme (22/12-2026) ───────────────────────────────

it('fremdriftsrammen «forbereder» er et livstegn, IKKE et vaerktoejskald', () => {
  // MUTATION: fjern `er_vaerktoej: false` fra rammen → «forbereder» bliver en foreloebig
  // vaerktoejsblok i traaden → fejler. Serveren sender flaget (core/services/stream_progress.py).
  let s = initialStreamState()
  s = streamReducer(s, workingStep({
    action: 'forbereder', detail: 'Samler kontekst…', status: 'running', er_vaerktoej: false, elapsed_s: 3, step: undefined,
  }) as never)
  expect(foreloebige(s)).toHaveLength(0)
  expect(s.workingStep).toBe('Samler kontekst…')
})
