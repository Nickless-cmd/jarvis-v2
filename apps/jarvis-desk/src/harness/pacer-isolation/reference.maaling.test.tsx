/**
 * MÅLING, ikke en vagt: Chat Modes og Code-standardpacerens fremvisning gennem de RIGTIGE hooks,
 * drevet af de samme leveringsplaner som Soft-simuleringen (`schedules.mjs`). Bruges som reference;
 * ingen produktionskode ændres, og hookene kaldes præcis som `MessageRow` kalder dem.
 *
 *   PACER_OUT=/tmp/ref.json npx vitest run src/harness/pacer-isolation/reference.maaling.test.tsx
 *
 * Uden `PACER_OUT` springes filen over, så den ikke belaster den almindelige suite.
 *
 * Ur: Chat-pacerens rAF styres manuelt i 60 Hz-skridt; Code-pacerens `setInterval(33 ms)` med
 * falske timere (samme teknik som `pacerKurve.maaling.test.tsx` og `usePacedBlocks.maaling.test.tsx`).
 * Leveringer lander mellem to ticks.
 */
import { writeFileSync } from 'node:fs'
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, it, vi } from 'vitest'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import { usePacedBlocks } from '../../lib/usePacedBlocks'
import type { ContentBlock } from '../../lib/sseProtocol'

type Plan = [number, number][]
type Punkt = { t: number; shown: number }
const FRAME = 1000 / 60
const modSti = './schedules.mjs'
const ORD = 'agenten læser filen og retter fejlen i den fælles model så målingen kan sammenlignes '
const tekstAf = (n: number) => ORD.repeat(Math.ceil(n / ORD.length) + 1).slice(0, n)
const blokke = (n: number): ContentBlock[] => [{ type: 'text', text: tekstAf(n), phase: 'commentary' }]
const laengde = (b: ContentBlock[]) => b.reduce((s, x) => s + (x.type === 'text' ? x.text.length : 0), 0)

const aktiv = Boolean(process.env.PACER_OUT)
const ud: Record<string, unknown> = { meta: { kilde: 'rigtige hooks, main', frameMs: FRAME }, chat: {}, code: {} }

describe.skipIf(!aktiv)('pacer-reference (rigtige hooks)', () => {
  let frames: ((t: number) => void)[] = []
  beforeEach(() => {
    frames = []
    vi.stubGlobal('requestAnimationFrame', vi.fn((cb: (t: number) => void) => { frames.push(cb); return frames.length }))
    vi.stubGlobal('cancelAnimationFrame', vi.fn())
  })
  afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

  function koerChat(plan: Plan, tailMs: number): Punkt[] {
    const sorteret = [...plan].sort((a, b) => a[0] - b[0])
    let kum = 0, ai = 0, ur = 0
    const { result, rerender } = renderHook(
      ({ b }: { b: ContentBlock[] }) => useChatPacedBlocks(b, { live: true, finalAnswerStarted: true, paceAllText: true, runId: 'ref' }),
      { initialProps: { b: [] as ContentBlock[] } },
    )
    const serie: Punkt[] = []
    const tEnd = (sorteret.at(-1)?.[0] ?? 0) + tailMs
    while (ur <= tEnd) {
      let aendret = false
      while (ai < sorteret.length && (sorteret[ai]?.[0] ?? Infinity) <= ur) { kum += sorteret[ai]?.[1] ?? 0; ai++; aendret = true }
      if (aendret) act(() => rerender({ b: blokke(kum) }))
      const cb = frames.shift()
      if (cb) act(() => cb(ur))
      serie.push({ t: Math.round(ur * 10) / 10, shown: laengde(result.current) })
      if (ai >= sorteret.length && laengde(result.current) >= kum && ur > (sorteret.at(-1)?.[0] ?? 0) + 1000) break
      ur += FRAME
    }
    return serie
  }

  function koerCode(plan: Plan, tailMs: number): Punkt[] {
    vi.useFakeTimers()
    const sorteret = [...plan].sort((a, b) => a[0] - b[0])
    let kum = 0, ai = 0, ur = 0
    const TICK = 33
    const { result, rerender } = renderHook(
      ({ b }: { b: ContentBlock[] }) => usePacedBlocks(b, true),
      { initialProps: { b: [] as ContentBlock[] } },
    )
    const serie: Punkt[] = []
    const tEnd = (sorteret.at(-1)?.[0] ?? 0) + tailMs
    while (ur <= tEnd) {
      let aendret = false
      while (ai < sorteret.length && (sorteret[ai]?.[0] ?? Infinity) <= ur) { kum += sorteret[ai]?.[1] ?? 0; ai++; aendret = true }
      if (aendret) act(() => rerender({ b: blokke(kum) }))
      act(() => { vi.advanceTimersByTime(TICK) })
      serie.push({ t: ur, shown: laengde(result.current) })
      if (ai >= sorteret.length && laengde(result.current) >= kum && ur > (sorteret.at(-1)?.[0] ?? 0) + 1000) break
      ur += TICK
    }
    vi.useRealTimers()
    return serie
  }

  it('kører alle planer gennem begge pacere', async () => {
    const S: any = await import(/* @vite-ignore */ modSti)
    const planer: Record<string, Plan> = {}
    if (process.env.PACER_SAET === 'kandidat') {
      // Kandidat-forsøgets planer (schedules.KANDIDAT_PLANER) — Chat som responsivitets-reference.
      for (const [navn, def] of Object.entries(S.KANDIDAT_PLANER as Record<string, { plan: Plan }>)) planer[navn] = def.plan
    } else {
      Object.assign(planer, S.RYTME)
      for (const cps of [60, 120, 400]) for (const gab of [100, 250, 400, 600]) planer[`impuls 1200 → ${cps} cps / ${gab} ms`] = S.impuls(1200, cps, gab, 40000)
      Object.assign(planer, S.PROFILER)
    }
    for (const [navn, plan] of Object.entries(planer)) {
      const lang = navn.startsWith('impuls')
      ;(ud.chat as Record<string, unknown>)[navn] = { plan, serie: koerChat(plan, lang ? 6000 : 15000) }
      ;(ud.code as Record<string, unknown>)[navn] = { plan, serie: koerCode(plan, lang ? 6000 : 15000) }
    }
    writeFileSync(process.env.PACER_OUT as string, JSON.stringify(ud))
  }, 600000)
})
