import { renderHook, act } from '@testing-library/react-native'
import { GLID_BUND_TAERSKEL_PX, GLID_MAX_PX, GLID_STOR_PX, useBundFoelger } from './voksGlid'

describe('useBundFoelger', () => {
  // Jests rAF er ikke billedtaktet — hele animationen ville køre i ét kald. Her drives billederne manuelt (16 ms ad gangen).
  let kø: Array<((t: number) => void) | null> = []
  let tid = 1000
  const origRaf = global.requestAnimationFrame
  const origCancel = global.cancelAnimationFrame
  beforeEach(() => {
    kø = []; tid = 1000
    global.requestAnimationFrame = ((cb: (t: number) => void) => { kø.push(cb); return kø.length }) as typeof requestAnimationFrame
    global.cancelAnimationFrame = ((id: number) => { kø[id - 1] = null }) as typeof cancelAnimationFrame
  })
  afterEach(() => { global.requestAnimationFrame = origRaf; global.cancelAnimationFrame = origCancel })

  const opsaet = async (slaaetFra = false) => {
    const scroll = jest.fn()
    const hook = await renderHook(() => useBundFoelger(scroll, slaaetFra))
    return { scroll, ...hook }
  }
  const billeder = async (n: number) => {
    for (let i = 0; i < n; i++) {
      tid += 16
      const nu = kø; kø = []
      await act(async () => { nu.forEach((cb) => cb?.(tid)) })
    }
  }
  const offsets = (scroll: jest.Mock) => scroll.mock.calls.map((c) => c[0] as number)

  it('et LINJETRIN (under tærsklen) tager den native bløde rulning — intet JS pr. billede', async () => {
    // MUTATION: fjern native-grenen → ingen scroll → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000) })      // første måling: intet at måle mod
    expect(scroll).not.toHaveBeenCalled()
    await act(async () => { result.current.maaltHoejde(1039) })
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll).toHaveBeenLastCalledWith(0, true)
    expect(kø.length).toBe(0)
  })

  it('en LANDING glider på en tidskonstant: aftagende offsets fra ~vækstens størrelse, aldrig et hop, ender på 0', async () => {
    // MUTATION: skriv 0 direkte i tik() → første offset er 0 → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1000 + 300) })
    await billeder(60)
    const o = offsets(scroll)
    expect(o.length).toBeGreaterThan(8)
    expect(o[0]).toBeGreaterThan(200)                                  // starter tæt på de 300, ikke ved 0
    for (let i = 1; i < o.length; i++) expect(o[i]).toBeLessThanOrEqual(o[i - 1]!)
    expect(Math.max(...o.slice(1).map((v, i) => o[i]! - v))).toBeLessThan(110)   // intet enkeltskridt over ~1/3 af landingen
    expect(o[o.length - 1]).toBe(0)
    expect(scroll.mock.calls.every((c) => c[1] === false)).toBe(true)
  })

  it('vækst mens en landing glider lægges oven i resten og bliver ÉN bevægelse', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1000 + GLID_STOR_PX + 40) })
    await billeder(2)
    await act(async () => { result.current.maaltHoejde(1000 + GLID_STOR_PX + 40 + 39) })   // et linjetrin midt i glidningen
    await billeder(80)
    const o = offsets(scroll)
    expect(Math.max(...o)).toBeGreaterThan(GLID_STOR_PX + 20)   // resten fra landingen + det nye linjetrin
    expect(o[o.length - 1]).toBe(0)
    expect(scroll.mock.calls.every((c) => c[1] === false)).toBe(true)   // ingen native rulning ovenpå JS-løkken
  })

  it('reduceret bevægelse og for stor vækst springer straks til bunden', async () => {
    const a = await opsaet(true)
    await act(async () => { a.result.current.maaltHoejde(1000); a.result.current.maaltHoejde(1300) })
    expect(a.scroll.mock.calls).toEqual([[0, false]])
    const b = await opsaet()
    await act(async () => { b.result.current.maaltHoejde(1000); b.result.current.maaltHoejde(1000 + GLID_MAX_PX + 1) })
    expect(b.scroll.mock.calls).toEqual([[0, false]])
  })

  it('sub-pixel-støj og indhold der bliver kortere ruller ikke', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1001); result.current.maaltHoejde(900) })
    await billeder(3)
    expect(scroll).not.toHaveBeenCalled()
  })

  it('en læser der trækker i listen bliver ikke trukket tilbage — og en igangværende landing stopper', async () => {
    // MUTATION: fjern `stop()` i laeserRoerer → landingen trækker hende tilbage → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1300) })
    await billeder(3)
    const foer = scroll.mock.calls.length
    await act(async () => { result.current.laeserRoerer() })
    await billeder(30)
    expect(scroll.mock.calls.length).toBe(foer)
    await act(async () => { result.current.maaltHoejde(1339) })
    await billeder(5)
    expect(scroll.mock.calls.length).toBe(foer)                         // følger ikke før hun står i bunden igen
    await act(async () => { result.current.offsetMaalt(GLID_BUND_TAERSKEL_PX + 50) })
    await act(async () => { result.current.maaltHoejde(1378) })
    expect(scroll.mock.calls.length).toBe(foer)
    await act(async () => { result.current.offsetMaalt(0) })
    await act(async () => { result.current.maaltHoejde(1417) })
    expect(scroll.mock.calls.length).toBeGreaterThan(foer)
  })

  it('glidFra: «dit svar begynder» glider fra den kendte position i stedet for at springe 400 px på tre billeder', async () => {
    // MUTATION: lad glidFra skrive 0 straks → første offset er 0 → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.glidFra(400) })
    await billeder(60)
    const o = offsets(scroll)
    expect(o[0]).toBeGreaterThan(300)
    for (let i = 1; i < o.length; i++) expect(o[i]).toBeLessThanOrEqual(o[i - 1]!)
    expect(o[o.length - 1]).toBe(0)
    expect(scroll.mock.calls.every((c) => c[1] === false)).toBe(true)
  })

  it('glidFra: allerede i bunden gør intet, og en ny samtale (over loftet) springer', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.glidFra(0.5) })
    expect(scroll).not.toHaveBeenCalled()
    await act(async () => { result.current.glidFra(20000) })
    expect(scroll.mock.calls).toEqual([[0, false]])
  })

  it('uden MVCP (fold, turens slut) er der intet at følge', async () => {
    // MUTATION: fjern `!mvcpAktiv` → ruller mod en listeposition ingen kompenserede → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1300, false) })
    await billeder(5)
    expect(scroll).not.toHaveBeenCalled()
  })

  it('nulstil gør næste måling til en ny grundlinje (session-skift) og stopper en landing', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1300) })
    await act(async () => { result.current.nulstil() })
    const n = scroll.mock.calls.length
    await act(async () => { result.current.maaltHoejde(5000) })
    await billeder(5)
    expect(scroll.mock.calls.length).toBe(n)
  })
})
