import { act, render, renderHook } from '@testing-library/react'
import { createRef } from 'react'
import { describe, expect, it } from 'vitest'
import { useVindueretHistorik, vindueStart, VINDUE_BASIS, VINDUE_TRIN } from './vindueretHistorik'

const msgs = (n: number) => Array.from({ length: n }, (_, i) => ({ id: `m${i}` }))
const ider = (n: number) => msgs(n).map((m) => m.id)

describe('vindueStart (rent regnestykke)', () => {
  it.each([
    [10, null, 0],
    [60, null, 0],
    [61, null, 1],
    [483, null, 423],
    [483, 'm100', 100],            // fastholdt top (udvidet) bliver stående
    [483, 'm500', 423],            // ukendt id: falder tilbage til halen
    [100, 'm90', 40],              // fastholdt top efter halens start: halen gælder
  ] as const)('%i beskeder, startId %s → start %i', (n, startId, forventet) => {
    expect(vindueStart(ider(n), startId)).toBe(forventet)
  })
})

describe('useVindueretHistorik', () => {
  const ref = createRef<HTMLElement>()
  it('monterer kun de seneste BASIS beskeder og tæller de skjulte', () => {
    const { result } = renderHook(() => useVindueretHistorik(msgs(483), 's1', ref))
    expect(result.current.synlige).toHaveLength(VINDUE_BASIS)
    expect(result.current.synlige[0]!.id).toBe('m423')
    expect(result.current.synlige.at(-1)!.id).toBe('m482')
    expect(result.current.skjulte).toBe(423)
  })

  it('en kort samtale vises helt, uden skjulte', () => {
    const { result } = renderHook(() => useVindueretHistorik(msgs(12), 's1', ref))
    expect(result.current.synlige).toHaveLength(12)
    expect(result.current.skjulte).toBe(0)
    act(() => result.current.visFlere())
    expect(result.current.synlige).toHaveLength(12)
  })

  it('visFlere henter TRIN ældre beskeder ind og fastholder toppen når nye beskeder kommer', () => {
    let liste = msgs(200)
    const { result, rerender } = renderHook(() => useVindueretHistorik(liste, 's1', ref))
    act(() => result.current.visFlere())
    expect(result.current.synlige).toHaveLength(VINDUE_BASIS + VINDUE_TRIN)
    const top = result.current.synlige[0]!.id
    liste = msgs(203)                     // tre nye beskeder
    rerender()
    expect(result.current.synlige[0]!.id).toBe(top)         // toppen står fast
    expect(result.current.synlige).toHaveLength(VINDUE_BASIS + VINDUE_TRIN + 3)
  })

  it('uden udvidelse glider vinduet med halen når nye beskeder kommer', () => {
    let liste = msgs(200)
    const { result, rerender } = renderHook(() => useVindueretHistorik(liste, 's1', ref))
    liste = msgs(205); rerender()
    expect(result.current.synlige).toHaveLength(VINDUE_BASIS)
    expect(result.current.synlige.at(-1)!.id).toBe('m204')
  })

  it('skift af samtale nulstiller vinduet', () => {
    let sid = 's1'
    const liste = msgs(300)
    const { result, rerender } = renderHook(() => useVindueretHistorik(liste, sid, ref))
    act(() => result.current.visFlere())
    expect(result.current.skjulte).toBe(300 - VINDUE_BASIS - VINDUE_TRIN)
    sid = 's2'; rerender()
    expect(result.current.skjulte).toBe(300 - VINDUE_BASIS)
  })

  it('sikrId monterer en ældre besked (med to beskeder luft) og siger om der blev udvidet', () => {
    const liste = msgs(300)
    const { result } = renderHook(() => useVindueretHistorik(liste, 's1', ref))
    expect(result.current.sikrId('m299')).toBe(false)       // allerede monteret
    expect(result.current.sikrId('findes-ikke')).toBe(false)
    let udvidet = false
    act(() => { udvidet = result.current.sikrId('m10') })
    expect(udvidet).toBe(true)
    expect(result.current.synlige[0]!.id).toBe('m8')
    expect(result.current.synlige.some((m) => m.id === 'm10')).toBe(true)
  })

  it('visFlere og sikrId er stabile funktioner (observeren genskabes ikke ved hver render)', () => {
    let liste = msgs(300)
    const { result, rerender } = renderHook(() => useVindueretHistorik(liste, 's1', ref))
    const a = result.current.visFlere, b = result.current.sikrId
    liste = msgs(301); rerender()
    expect(result.current.visFlere).toBe(a)
    expect(result.current.sikrId).toBe(b)
  })

  it('holder rullepositionen når indhold kommer OVEN over: scrollTop justeres præcist med forskellen i scrollHeight', () => {
    const c = document.createElement('div')
    let rendereret = 0
    Object.defineProperty(c, 'scrollHeight', { get: () => 5000 + rendereret * 30 })   // hver monteret besked = 30 px
    c.scrollTop = 300
    const cref = { current: c as HTMLElement }
    const liste = msgs(300)
    const { result } = renderHook(() => { const v = useVindueretHistorik(liste, 's1', cref); rendereret = v.synlige.length; return v })
    expect(rendereret).toBe(VINDUE_BASIS)
    act(() => result.current.visFlere())
    expect(rendereret).toBe(VINDUE_BASIS + VINDUE_TRIN)
    expect(c.scrollTop).toBe(300 + VINDUE_TRIN * 30)       // 40 nye beskeder × 30 px oven over
  })

  it('NEGATIV KONTROL: uden en udvidelse røres scrollTop ikke', () => {
    const c = document.createElement('div')
    Object.defineProperty(c, 'scrollHeight', { get: () => 9000 })
    c.scrollTop = 123
    const cref = { current: c as HTMLElement }
    let liste = msgs(300)
    const { rerender } = renderHook(() => useVindueretHistorik(liste, 's1', cref))
    liste = msgs(301); rerender()
    expect(c.scrollTop).toBe(123)
  })
})

describe('VisAeldre', () => {
  it('viser antallet, kalder onVis ved klik, og forsvinder når intet er skjult', async () => {
    const { VisAeldre } = await import('../components/code/VisAeldre')
    let kald = 0
    const r = render(<VisAeldre skjulte={423} onVis={() => { kald++ }} containerRef={createRef()} />)
    const knap = r.getByRole('button')
    expect(knap.textContent).toContain('423')
    knap.click()
    expect(kald).toBe(1)
    r.rerender(<VisAeldre skjulte={0} onVis={() => { kald++ }} containerRef={createRef()} />)
    expect(r.queryByTestId('vis-aeldre')).toBeNull()
  })

  it('henter automatisk ind når rækken kommer i nærheden (IntersectionObserver), og observerer ikke når intet er skjult', async () => {
    const { VisAeldre } = await import('../components/code/VisAeldre')
    const oprettet: Array<{ cb: (p: Array<{ isIntersecting: boolean }>) => void; opts: IntersectionObserverInit | undefined; afbrudt: boolean }> = []
    const g = globalThis as unknown as { IntersectionObserver: unknown }
    const gammel = g.IntersectionObserver
    g.IntersectionObserver = class { constructor(cb: never, opts?: IntersectionObserverInit) { oprettet.push({ cb, opts, afbrudt: false }) } observe() {} disconnect() { oprettet.at(-1)!.afbrudt = true } }
    try {
      let kald = 0
      const onVis = () => { kald++ }
      const r = render(<VisAeldre skjulte={100} onVis={onVis} containerRef={createRef()} />)
      expect(oprettet).toHaveLength(1)
      expect(oprettet[0]!.opts?.rootMargin).toBe('800px 0px 0px 0px')
      oprettet[0]!.cb([{ isIntersecting: false }]); expect(kald).toBe(0)
      oprettet[0]!.cb([{ isIntersecting: true }]); expect(kald).toBe(1)
      r.rerender(<VisAeldre skjulte={0} onVis={onVis} containerRef={createRef()} />)
      expect(oprettet).toHaveLength(1)                      // ingen ny observer når intet er skjult
    } finally { g.IntersectionObserver = gammel }
  })
})
