/**
 * SPRING I PACEREN — en `jarvis-ui`-flade må aldrig rulles halvt (Bjørn 29/10-2026).
 *
 * ## Symptomet der blev målt
 *
 * Paceren ruller `target` tegn for tegn (48 tegn/s) og er BLIND for struktur:
 * den ved ikke hvad en fence er. Når svaret indeholder
 *
 *     ```jarvis-ui
 *     {"type":"callout",…}
 *     ```
 *
 * rullede den rå JSON ind i en åben fence. `stabilizeStreamingMarkdown` lukker
 * den åbne fence midlertidigt, så react-markdown ser en LUKKET kodeblok med
 * halv JSON — og derfor voksede en kodeboks linje for linje, hvorefter fladen
 * poppede ind i ét hug da JSON'en blev komplet.
 *
 * ## Kontrakten der måles her
 *
 *   1. Er fladen KOMPLET i target: cursoren springer over den i ét spring, og
 *      prosaen EFTER fladen fortsætter pacingen normalt.
 *   2. Er fladen UKOMPLET: cursoren står stille ved fence-start. Intet af
 *      JSON'en bliver nogensinde synligt.
 *   3. `shown` er fortsat et PRÆFIKS af target — springet flytter bare cursoren.
 *   4. Mermaid-stien er UÆNDRET (regression): den rulles som før.
 *
 * `requestAnimationFrame` styres manuelt, så hvert trin kan inspiceres; en
 * test der venter på browserens frames kan ikke se de mellemtilstande hvor
 * fejlen faktisk bor.
 */
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ContentBlock } from './sseProtocol'
import { useChatPacedBlocks } from './useChatPacedBlocks'

let frames: FrameRequestCallback[] = []

function flushFrame(ms: number): void {
  const ko = frames
  frames = []
  for (const cb of ko) cb(ms)
}

function tekst(blokke: ContentBlock[]): string {
  return blokke.filter((b) => b.type === 'text').map((b) => (b as { text: string }).text).join('')
}

function opsæt(text: string) {
  const blokke: ContentBlock[] = [{ type: 'text', text } as ContentBlock]
  return renderHook(() => useChatPacedBlocks(blokke, {
    live: true,
    finalAnswerStarted: true,
    paceAllText: true,
    runId: 'run-flade',
  }))
}

/** Kør frames ÉT ad gangen og gem hver vist tilstand — mellemtilstandene ER målet. */
function rulOgSaml(view: { result: { current: ContentBlock[] } }, antal = 400): string[] {
  const set: string[] = []
  let t = 0
  for (let i = 0; i < antal; i += 1) {
    t += 16
    act(() => flushFrame(t))
    set.push(tekst(view.result.current))
  }
  return set
}

const FLADE = '```jarvis-ui\n{"type":"callout","tone":"info","title":"T","body":"B"}\n```'
const FOER = 'Før.\n\n'
const EFTER = '\n\nEfter med prosa.'

describe('useChatPacedBlocks — spring over jarvis-ui-flader', () => {
  beforeEach(() => {
    frames = []
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      frames.push(cb)
      return frames.length
    })
    vi.stubGlobal('cancelAnimationFrame', () => undefined)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it.each(['flade-ankomst', 'flade-ankomst-ren'])('holds later chunks until %s finishes, even after stop', (animationName) => {
    const surface = { animationName, playState: 'running' }
    const getAnimations = vi.fn(() => [surface, { animationName: 'shimmer', playState: 'running' }])
    const host = Object.assign(document.createElement('div'), { getAnimations })
    const before = 'Før 🐾\n\n' + FLADE
    const view = renderHook(({ tail, live }) => useChatPacedBlocks(
      [{ type: 'text', text: before }, { type: 'text', text: tail }],
      { live, finalAnswerStarted: true, runId: 'r', surfaceHost: { current: host } },
    ), { initialProps: { tail: '', live: true } })
    let time = 0
    const tick = () => act(() => flushFrame(time += 16))
    while (tekst(view.result.current) !== before && time < 1000) tick()
    expect(tekst(view.result.current)).toBe(before)
    view.rerender({ tail: EFTER, live: false })
    for (let i = 0; i < 20; i++) tick()
    expect(tekst(view.result.current)).toBe(before)
    surface.playState = 'finished'
    for (let i = 0; i < 4; i++) tick()
    expect(tekst(view.result.current).length).toBeGreaterThan(before.length)
    expect(tekst(view.result.current)).not.toBe(before + EFTER)
    for (let i = 0; i < 80; i++) tick()
    expect(tekst(view.result.current)).toBe(before + EFTER)
  })

  it('waits for the last soft blink created after the surface commits', () => {
    const animations: { id: string; playState: string }[] = []
    const host = Object.assign(document.createElement('div'), { getAnimations: () => animations.slice() })
    const before = FOER + FLADE
    const text = before + EFTER
    const view = renderHook(() => useChatPacedBlocks([{ type: 'text', text }], {
      live: true, finalAnswerStarted: true, surfaceHost: { current: host },
    }))
    let time = 0
    const tick = () => act(() => flushFrame(time += 16))
    while (tekst(view.result.current) !== before && time < 1000) tick()
    expect(tekst(view.result.current)).toBe(before)
    // The MutationObserver creates animations after React's layout effects.
    const last = { id: 'jarvis-soft-blink', playState: 'running' }
    animations.push({ id: 'jarvis-soft-blink', playState: 'finished' }, last, { id: 'shimmer', playState: 'running' })
    for (let i = 0; i < 32; i++) tick()
    expect(tekst(view.result.current)).toBe(before)
    last.playState = 'finished'
    for (let i = 0; i < 4; i++) tick()
    expect(tekst(view.result.current).length).toBeGreaterThan(before.length)
  })

  it('does not strand trailing text if a surface animation never completes', () => {
    const host = Object.assign(document.createElement('div'), {
      getAnimations: () => [{ animationName: 'flade-ankomst', playState: 'running' }],
    })
    const text = FOER + FLADE + EFTER
    const view = renderHook(() => useChatPacedBlocks([{ type: 'text', text }], {
      live: true, finalAnswerStarted: true, surfaceHost: { current: host },
    }))
    expect(rulOgSaml(view, 170).at(-1)).toBe(text)
  })

  it('springer over en KOMPLET flade — JSON bliver aldrig synlig halvt', () => {
    const view = opsæt(FOER + FLADE + EFTER)
    const set = rulOgSaml(view)

    const halve = set.filter((vist) => vist.includes('```jarvis-ui') && !vist.includes(FLADE))
    expect(halve).toEqual([])

    // Springet skete: fladen står komplet i den viste tekst.
    expect(set.some((vist) => vist.includes(FLADE))).toBe(true)

    // Prosaen EFTER fladen rulles fortsat — springet må ikke sluge halen.
    expect(set[set.length - 1]).toBe(FOER + FLADE + EFTER)
    const mellem = set.filter((vist) => vist.includes(FLADE) && !vist.endsWith(EFTER))
    expect(mellem.length).toBeGreaterThan(0)
  })

  it('holder cursoren ved en UKOMPLET flade — intet af JSONen bliver synligt', () => {
    const view = opsæt(FOER + '```jarvis-ui\n{"type":"callout","tit')
    const set = rulOgSaml(view, 120)

    for (const vist of set) {
      expect(vist).not.toContain('"type"')
      expect(vist).not.toContain('jarvis-ui\n{')
    }
    // Cursoren står stille PRÆCIS ved fence-start.
    expect(set[set.length - 1]).toBe(FOER)
  })

  it('REGRESSION: en mermaid-fence springes IKKE — den rulles tegn for tegn som før', () => {
    const MERMAID = '```mermaid\ngraph TD\n  A-->B\n```'
    const view = opsæt(FOER + MERMAID + EFTER)
    const set = rulOgSaml(view, 300)

    const halve = set.filter((vist) => vist.includes('```mermaid') && !vist.includes(MERMAID))
    expect(halve.length).toBeGreaterThan(0)
  })
})

describe('PNG-ankre i slutsvaret', () => {
  afterEach(() => vi.unstubAllGlobals())
  it('venter på den navngivne PNG og dens blink før næste linje', () => {
    frames = []
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => frames.push(cb))
    vi.stubGlobal('cancelAnimationFrame', () => {})
    const blink = { id: 'jarvis-soft-blink', playState: 'running' }
    const host = Object.assign(document.createElement('div'), { getAnimations: () => [blink] })
    const before = 'Før 🐾\n'
    const marker = '⟦flade:png-a⟧'
    const text = before + marker + '\nEfter'
    const view = renderHook(({ ready }) => useChatPacedBlocks(
      [{ type: 'text', text, code_answer_start: true }, ...(ready ? [{ type: 'image' as const,
        attachment_id: 'png-a', delivery: 'published' as const }] : [])],
      { live: true, publicationOpen: true, finalAnswerStarted: true, runId: 'diagram', surfaceHost: { current: host } },
    ), { initialProps: { ready: false } })
    let t = 0
    const tick = () => act(() => flushFrame(t += 16))
    for (let n = 0; n < 100; n++) tick()
    expect(tekst(view.result.current)).toBe(before)
    view.rerender({ ready: true })
    for (let n = 0; n < 12; n++) tick()
    expect(tekst(view.result.current)).toBe(before + marker)
    blink.playState = 'finished'
    for (let n = 0; n < 100; n++) tick()
    expect(tekst(view.result.current)).toBe(text)
  })
})

it('releases remaining text at stream end if a marker never resolves', () => {
  frames = []
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => frames.push(cb))
  vi.stubGlobal('cancelAnimationFrame', () => {})
  try {
    const text = 'Før ⟦flade:ukendt⟧ efter'
    const view = renderHook(({ open }) => useChatPacedBlocks(
      [{ type: 'text', text, code_answer_start: true }],
      { live: true, finalAnswerStarted: true, publicationOpen: open, runId: 'missing' },
    ), { initialProps: { open: true } })
    for (let n = 1; n <= 80; n++) act(() => flushFrame(n * 16))
    expect(tekst(view.result.current)).toBe('Før ')
    view.rerender({ open: false })
    for (let n = 81; n <= 200; n++) act(() => flushFrame(n * 16))
    expect(tekst(view.result.current)).toBe(text)
  } finally {
    vi.unstubAllGlobals()
  }
})
