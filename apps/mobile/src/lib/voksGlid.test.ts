import { renderHook, act } from '@testing-library/react-native'
import { GLID_BUND_TAERSKEL_PX, GLID_MAX_PX, useBundFoelger } from './voksGlid'

describe('useBundFoelger', () => {
  const opsaet = async (slaaetFra = false) => {
    const scroll = jest.fn()
    const hook = await renderHook(() => useBundFoelger(scroll, slaaetFra))
    return { scroll, ...hook }
  }

  it('en linjes vækst i bunden ruller blødt til bunden', async () => {
    // MUTATION: fjern scrollTilBund-kaldet → intet scroll → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000) })      // første måling: intet at måle mod
    expect(scroll).not.toHaveBeenCalled()
    await act(async () => { result.current.maaltHoejde(1039) })
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll).toHaveBeenLastCalledWith(true)
  })

  it('reduceret bevægelse ruller uden animation', async () => {
    const { scroll, result } = await opsaet(true)
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1039) })
    expect(scroll).toHaveBeenLastCalledWith(false)
  })

  it('vækst over loftet (ny samtale/indlæsning) springer i stedet for at rulle', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1000 + GLID_MAX_PX + 1) })
    expect(scroll).toHaveBeenLastCalledWith(false)
  })

  it('sub-pixel-støj og indhold der bliver kortere ruller ikke', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1001); result.current.maaltHoejde(900) })
    expect(scroll).not.toHaveBeenCalled()
  })

  it('en læser der trækker i listen bliver ikke trukket tilbage — før hun står i bunden igen', async () => {
    // MUTATION: fjern `foelger`-tjekket → ruller mens hun læser → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.laeserRoerer() })
    await act(async () => { result.current.maaltHoejde(1039) })
    expect(scroll).not.toHaveBeenCalled()
    await act(async () => { result.current.offsetMaalt(GLID_BUND_TAERSKEL_PX + 50) })   // stadig oppe
    await act(async () => { result.current.maaltHoejde(1078) })
    expect(scroll).not.toHaveBeenCalled()
    await act(async () => { result.current.offsetMaalt(0) })                            // tilbage i bunden
    await act(async () => { result.current.maaltHoejde(1117) })
    expect(scroll).toHaveBeenCalledTimes(1)
  })

  it('uden MVCP (fold, turens slut) er der intet at følge', async () => {
    // MUTATION: fjern `!mvcpAktiv` → ruller mod en listeposition ingen kompenserede → fejler.
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.maaltHoejde(1039, false) })
    expect(scroll).not.toHaveBeenCalled()
  })

  it('nulstil gør næste måling til en ny grundlinje (session-skift)', async () => {
    const { scroll, result } = await opsaet()
    await act(async () => { result.current.maaltHoejde(1000); result.current.nulstil(); result.current.maaltHoejde(5000) })
    expect(scroll).not.toHaveBeenCalled()
  })
})
