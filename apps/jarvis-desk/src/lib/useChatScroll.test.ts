/**
 * Testene for scroll-koordinatoren (spec'ens punkt 1a og 1b(a)).
 *
 * Hver test er mutationsprøvet: den adfærd testen påstår at måle er slået fra,
 * og testen er set fejle. Mutationerne står i kommentaren over den enkelte test.
 * En grøn test der ikke kan slås fra måler ingenting (spec'ens test-disciplin 7).
 *
 * Målene er sat som `top() === max()`, ikke som et fast tal: det er dét testen
 * mener — «ruden står i bunden» — og det holder når indholdet vokser undervejs.
 *
 * Afregningen (1b(a)) måles mod DSH's egne tal: tærskel 25 px, interval 500 ms.
 */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { act, renderHook } from '@testing-library/react'
import {
  useChatScroll,
  PIN_INTERVAL_MS,
  FOELG_TAERSKEL_PX,
  SCROLL_SAMPLE_INTERVAL_MS,
  EFTERSLAEB_MS,
  GLID_EFTERSLAEB_MS,
  GLID_MAKS_PX,
} from './useChatScroll'

interface Maal {
  el: HTMLElement
  top: () => number
  /** Den største scrollTop browseren ville tillade. */
  max: () => number
  antalSkrivninger: () => number
  voksTil: (h: number) => void
  saetHoejde: (h: number) => void
  /** Browserens `scrollend` — afregner et afventende læser-input straks. */
  slut: () => void
}

/**
 * jsdom har ingen layout: vi styrer selv målene, som browseren ville gøre.
 *
 * Elementet er en ÆGTE node, ikke et objekt: koordinatoren hænger sin
 * `scrollend`-lytter på containeren, så testen skal kunne sende et rigtigt event.
 */
function rude(indholdshoejde: number, hoejde = 500): Maal {
  let top = indholdshoejde - hoejde
  let skrivninger = 0
  let scrollHeight = indholdshoejde
  let clientHeight = hoejde
  const max = () => Math.max(0, scrollHeight - clientHeight)
  const el = document.createElement('div')
  Object.defineProperty(el, 'scrollTop', {
    get: () => top,
    // Browseren CLAMPER: koden skriver `scrollHeight`, men ruden kan ikke komme
    // længere end `scrollHeight - clientHeight`. Uden clamps her ville testen
    // måle hvilket tal der blev skrevet, ikke hvor ruden endte.
    set: (v: number) => { skrivninger++; top = Math.min(v, max()) },
    configurable: true,
  })
  Object.defineProperty(el, 'scrollHeight', { get: () => scrollHeight, configurable: true })
  Object.defineProperty(el, 'clientHeight', { get: () => clientHeight, configurable: true })
  return {
    el,
    top: () => top,
    max,
    antalSkrivninger: () => skrivninger,
    voksTil: (h) => { scrollHeight = h },
    saetHoejde: (h) => { clientHeight = h },
    slut: () => { el.dispatchEvent(new Event('scrollend')) },
  }
}

/** jsdom har ingen ResizeObserver — vi fanger instanserne så testen kan fyre dem. */
class MockRO {
  static alle: MockRO[] = []
  private cb: () => void
  constructor(cb: () => void) { this.cb = cb; MockRO.alle.push(this) }
  observe() { /* elementet er underforstået i testen */ }
  unobserve() { /* ingen brug for den */ }
  disconnect() { MockRO.alle = MockRO.alle.filter((r) => r !== this) }
  fyr() { this.cb() }
}

beforeEach(() => {
  MockRO.alle = []
  globalThis.ResizeObserver = MockRO as unknown as typeof ResizeObserver
})
afterEach(() => { vi.useRealTimers() })

function opsæt(maal: Maal, props: { arbejder?: boolean; aktiv?: boolean; pacer?: boolean; glid?: boolean } = {}) {
  const ref = { current: null as HTMLElement | null }
  const hook = renderHook(
    (p: { arbejder: boolean; aktiv: boolean; pacer?: boolean; glid?: boolean }) => useChatScroll(ref, p),
    { initialProps: { arbejder: false, aktiv: false, pacer: false, ...props } as { arbejder: boolean; aktiv: boolean; pacer?: boolean; glid?: boolean } },
  )
  act(() => { hook.result.current.containerRef(maal.el) })
  return { hook, ref }
}

describe('useChatScroll — den ene skriver', () => {
  it('pinner til bund når indholdet vokser UDEN en React-opdatering (17/9-nettet)', () => {
    // MUTATION: fjern intervallet i effekten → ruden bliver på 500 mens max er
    // 1300 → fejler. Det er 17/9-tilfældet: et svar lander ad en vej hvor
    // hverken stream-blokke, follow-blokke eller besked-antallet ændrer sig.
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { aktiv: true })
    maal.voksTil(1800)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS) })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('holder et læser-input afventende — og lader væksten i mellemtiden stå', () => {
    // Det er hele 1b(a): beslutningen må ikke falde mens layoutet endnu ikke har
    // sat sig, for så kan væksten spise en lille scroll-bevægelse.
    //
    // MUTATION 1: fjern `if (afventendeRef.current) return` i melder → nettet
    //   skriver til gulvet mens inputtet er uafregnet → antalSkrivninger vokser → fejler.
    // MUTATION 2: kald `foelgNu()` i stedet for at armere timeren i onScroll →
    //   ruden rives til bund straks → top bliver max → fejler.
    vi.useFakeTimers()
    const maal = rude(2000) // max = 1500; vi står i bunden
    const { hook } = opsæt(maal, { aktiv: true })
    act(() => { maal.el.scrollTop = 1400; hook.result.current.onScroll() }) // 100 px op
    // Intet er afgjort endnu: vi følger stadig, og læseren holder sin position.
    expect(hook.result.current.atBottom).toBe(true)
    const foer = maal.antalSkrivninger()
    maal.voksTil(2400)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(1400)
    expect(maal.antalSkrivninger()).toBe(foer)
    // Først nu, på den friske geometri, falder beslutningen.
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(false)
  })

  it('afregner af sig selv efter SCROLL_SAMPLE_INTERVAL_MS når scrollend udebliver', () => {
    // MUTATION: fjern armningen (`window.setTimeout(afregn, …)`) → atBottom
    // forbliver true → fejler.
    vi.useFakeTimers()
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() })
    expect(hook.result.current.atBottom).toBe(true)
    act(() => { vi.advanceTimersByTime(SCROLL_SAMPLE_INTERVAL_MS - 1) })
    expect(hook.result.current.atBottom).toBe(true)
    act(() => { vi.advanceTimersByTime(1) })
    expect(hook.result.current.atBottom).toBe(false)
  })

  it('50 px fra gulvet er IKKE i bunden — det er over DSH-tærsklen på 25', () => {
    // MUTATION: sæt FOELG_TAERSKEL_PX til 120 (den gamle værdi her) → 50 ≤ 120 →
    // atBottom bliver true → fejler. Det er denne test der holder tallet fast.
    const maal = rude(2000) // max = 1500
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 1450; hook.result.current.onScroll() }) // 50 px op
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(false)
  })

  it('inden for tærsklen beholder følget efter afregningen', () => {
    // MUTATION: sæt FOELG_TAERSKEL_PX til 0 → 20 > 0 → slipper → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 1480; hook.result.current.onScroll() }) // 20 px op
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('en levering uden læserbevægelse flytter ikke ejerskabet — den holder gulvet', () => {
    // MUTATION: fjern `if (!flyttet) { …; return }` i onScroll → leveringen falder
    // igennem til «anden læserbevægelse», armerer en afregning og pinner ikke →
    // ruden bliver på 1500 mens gulvet er 1900 → fejler.
    const maal = rude(2000) // max = 1500, i bunden
    const { hook } = opsæt(maal, { aktiv: false }) // intet net der skriver for os
    maal.voksTil(2400) // gulvet flytter til 1900; vores top står stille
    act(() => { hook.result.current.onScroll() }) // levering UDEN at positionen flyttede sig
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('pin-start rydder et afventende læser-input', () => {
    // DSH: «Submitting transcript input or steering immediately restores tail
    // following and clears an older pending reader sample.»
    //
    // MUTATION: fjern `afbrydAfventende()` i `foelgNu` → det afventende input står
    // stadig → melder('indhold') holdes tilbage → ruden følger ikke → fejler.
    vi.useFakeTimers()
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() }) // afventende
    act(() => { hook.rerender({ arbejder: true, aktiv: true }) }) // pin-start
    maal.voksTil(2600)
    act(() => { hook.result.current.melder('indhold') })
    expect(maal.top()).toBe(maal.max())
  })

  it('rører IKKE ruden når brugeren har scrollet op', () => {
    // MUTATION: fjern `if (afventendeRef.current) return` i melder → nettet river
    // ruden ned til gulvet mens man læser → fejler.
    vi.useFakeTimers()
    const maal = rude(2000)
    const { hook } = opsæt(maal, { aktiv: true })
    act(() => { maal.el.scrollTop = 300; hook.result.current.onScroll() })
    act(() => { maal.slut() }) // afregnet: 300 er langt fra gulvet
    expect(hook.result.current.atBottom).toBe(false)
    const foer = maal.antalSkrivninger()
    maal.voksTil(2400)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(300)
    expect(maal.antalSkrivninger()).toBe(foer)
  })

  it('skriver ikke når ruden allerede står i bund — så vores skrivning ikke nulstiller brugerens scroll', () => {
    // MUTATION: fjern «kun hvis rykket»-guarden i skrivTilBund → der skrives
    // hvert tick → fejler. Dette er beviset for at der er ÉN skriver: en
    // skrivning der ikke ændrer noget må ikke fyre et scroll-event, for det
    // ville nulstille brugerens «jeg har scrollet op» hvert kvarte sekund.
    vi.useFakeTimers()
    const maal = rude(1000)
    opsæt(maal, { aktiv: true })
    const foer = maal.antalSkrivninger()
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.antalSkrivninger()).toBe(foer)
  })

  it('pinner når containeren krymper — banneret dukker op uden at indholdet ændrer sig', () => {
    // MUTATION: fjern ResizeObserver-effekten → ingen instans → fejler på
    // længden alene. Kant-tilfælde 5 i spec'ens tabel.
    const maal = rude(1000, 500) // står i bund
    opsæt(maal)
    expect(MockRO.alle).toHaveLength(1)
    maal.saetHoejde(400) // containeren bliver lavere; vi står nu 100 px over bunden
    act(() => { MockRO.alle[0]!.fyr() })
    expect(maal.top()).toBe(maal.max())
  })

  it('opretter ResizeObserveren når transcripten dukker op — ikke kun ved mount (kold sti)', () => {
    // MUTATION: gør effekten afhængig af `ref` i stedet for `container` →
    // observeren oprettes ved mount hvor ref.current er null → fejler.
    // Transcripten er betinget monteret (tom-samtale-grenen), så dette er den
    // sti ChatViews gamle `[atBottom]`-afhængighed ikke dækkede.
    const maal = rude(1000)
    const ref = { current: null as HTMLElement | null }
    const hook = renderHook((p: { arbejder: boolean; aktiv: boolean }) => useChatScroll(ref, p),
      { initialProps: { arbejder: false, aktiv: false } })
    expect(MockRO.alle).toHaveLength(0)
    act(() => { hook.result.current.containerRef(maal.el) })
    expect(MockRO.alle).toHaveLength(1)
  })

  it('springer til bund når dit eget svar begynder', () => {
    // MUTATION: fjern `pin-start`-grenen i melder → atBottom bliver falsk og
    // ruden står på 100 → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() })
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(false)
    act(() => { hook.rerender({ arbejder: true, aktiv: true }) })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('ny session lander i bunden, også når man stod scrollet op i den forrige', () => {
    // MUTATION: fjern `ny-session`-grenen → ruden bliver på 100 → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() })
    act(() => { hook.result.current.melder('ny-session') })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('tæller ulæste når man ikke står i bunden, og følger med når man gør', () => {
    // MUTATION: lad `ny-besked` skrive ubetinget → ruden flytter sig fra 100
    // mens man læser → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() })
    act(() => { maal.slut() })
    act(() => { hook.result.current.melder('ny-besked') })
    expect(hook.result.current.unread).toBe(1)
    expect(maal.top()).toBe(100)

    // Tilbage til bunden, og indholdet vokser: næste besked skal FØLGES.
    act(() => { maal.el.scrollTop = maal.max(); hook.result.current.onScroll() })
    maal.voksTil(2400)
    act(() => { hook.result.current.melder('ny-besked') })
    expect(hook.result.current.unread).toBe(0)
    expect(maal.top()).toBe(maal.max())
  })

  it('til-bund-pilen springer til bund og nulstiller tælleren', () => {
    // MUTATION: fjern `til-bund`-grenen → ruden bliver på 100 → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 100; hook.result.current.onScroll() })
    act(() => { hook.result.current.melder('ny-besked') })
    expect(hook.result.current.unread).toBe(1)
    act(() => { hook.result.current.melder('til-bund') })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.unread).toBe(0)
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('holder ikke rullen i bund når der ikke arbejdes', () => {
    // MUTATION: fjern `if (!aktiv) return` → intervallet kører → fejler.
    vi.useFakeTimers()
    const maal = rude(1000)
    opsæt(maal, { aktiv: false })
    maal.voksTil(1800)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(500)
  })

  it('stopper intervallet når arbejdet slutter', () => {
    // MUTATION: fjern `if (!aktiv) return` → intervallet fortsætter efter
    // rerender → ruden følger vækst EFTER efterslæbs-vinduet → fejler.
    //
    // 25/10-2026: efterslæbet (tre tidspunkter, maks 350 ms) følger den
    // afsluttende vækst med vilje — det er en ANDEN mekanisme og er testet for
    // sig. Her måles intervallet: efter vinduet skal ruden stå stille, uanset
    // hvor meget der vokser bagefter. Ellers ville et svar holde rullen fanget
    // i al evighed.
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { aktiv: true })
    act(() => { hook.rerender({ arbejder: false, aktiv: false }) })
    act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })
    const stille = maal.top()
    maal.voksTil(1800)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(stille)
  })

  it('stopper intervallet når hooken afmonteres', () => {
    // MUTATION: fjern cleanup'en (`clearInterval`) → intervallet lever videre → fejler.
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { aktiv: true })
    hook.unmount()
    maal.voksTil(2400)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(500)
  })

  it('melder ikke resize når man er scrollet op', () => {
    // MUTATION: fjern `if (afventendeRef.current) return` i resize-grenen OG
    // `if (foelgerRef.current)`-værnet → ruden rives ned når layoutet ændrer sig
    // mens man læser → fejler.
    const maal = rude(2000)
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 300; hook.result.current.onScroll() })
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(false)
    maal.saetHoejde(400)
    act(() => { MockRO.alle[0]!.fyr() })
    expect(maal.top()).toBe(300)
  })

  it('afregner ikke et afventende input ved resize — DSH: onResize giver plads til læseren', () => {
    // MUTATION: fjern `if (afventendeRef.current) return` i resize-grenen →
    // ruden rives til gulvet mens læserens input endnu ikke er afregnet → fejler.
    const maal = rude(2000) // max = 1500
    const { hook } = opsæt(maal)
    act(() => { maal.el.scrollTop = 1400; hook.result.current.onScroll() }) // afventende
    maal.saetHoejde(400) // gulvet flytter til 1600
    act(() => { MockRO.alle[0]!.fyr() })
    expect(maal.top()).toBe(1400)
    expect(hook.result.current.atBottom).toBe(true) // stadig uafgjort, ikke sluppet
  })

  it('FOELG_TAERSKEL_PX og SCROLL_SAMPLE_INTERVAL_MS er DSH\'s målte tal', () => {
    // MUTATION: ændr et af tallene uden at ændre kilden → fejler. Testen findes
    // fordi begge tal ER kontrakten: de er læst i DSH's kode, ikke gættet, og de
    // skal ikke «justeres lidt» uden at nogen tager stilling til hvorfor.
    expect(FOELG_TAERSKEL_PX).toBe(25)
    expect(SCROLL_SAMPLE_INTERVAL_MS).toBe(500)
  })
})

describe('useChatScroll — composerens vækst er ikke en læserbevægelse', () => {
  it('composerens vækst må ikke akkumulere til at slippe bunden (3.-linje-hoppet)', () => {
    // Målt 20/10-2026: composeren har `rows={2}` + `min-height: 48px`, så den
    // vokser FØRST ved 3. linje — og der hoppede chatview, mens 4. linje var rolig.
    // Forklaringen er akkumulation: 12,5 px (2. linje) + 23,25 px (3. linje)
    // = 35,75 px > FOELG_TAERSKEL_PX (25). Afregningen konkluderede derfor at
    // læseren havde forladt bunden; den beslutning flipper `atBottom`, slukker
    // bund-fade'en og tænder JumpToLatest — dét er hoppet. Ved 4. linje var
    // tilstanden allerede «sluppet», så intet nyt skete.
    //
    // MUTATION: fjern `- viewportDeltaRef.current` i afregn → 36,75 > 25 →
    // atBottom bliver false → fejler.
    vi.useFakeTimers()
    const maal = rude(2000) // gulv = 1500
    const { hook } = opsæt(maal, { aktiv: false })
    // Læseren rører hjulet 1 px op: uafregnet, intet afgjort endnu.
    act(() => { maal.el.scrollTop = 1499; hook.result.current.onScroll() })
    // Composeren vokser: 2. linje (+12,5) og 3. linje (+23,25).
    maal.saetHoejde(487.5)
    act(() => { MockRO.alle.forEach((r) => r.fyr()) })
    maal.saetHoejde(464.25)
    act(() => { MockRO.alle.forEach((r) => r.fyr()) })
    // Afregningen falder: læseren stod 1 px fra gulvet — ikke 36,75 px fra.
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('en læser der har scrollet op rykkes ikke af composerens vækst', () => {
    // Værn mod over-retning: viewport-korrektionen må ikke gøre koordinatoren
    // til en der stjæler scrollen tilbage fra en der læser længere oppe.
    const maal = rude(2000)
    const { hook } = opsæt(maal, { aktiv: false })
    act(() => { maal.el.scrollTop = 500; hook.result.current.onScroll() })
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(false)
    maal.saetHoejde(464.25)
    act(() => { MockRO.alle.forEach((r) => r.fyr()) })
    expect(maal.top()).toBe(500)
    expect(hook.result.current.atBottom).toBe(false)
  })

  it('composer-vækst tænder ikke scroll-til-bund-pilen — rullen i bund ER beslutningen', () => {
    // MÅLT 31/10-2026 (side-9ac73a90fe) i ÆGTE Chromium 130, ikke i jsdom:
    //   composer vokser 400→425→448 px  → scrollTop står STILLE (1801) mens
    //                                     gulvet hæves til 1849 — INTET scroll-event
    //   composer krymper 400→300 px     → ét scroll-event, rullen ender på gulvet
    // Kæden «onScroll nulstiller viewportDelta → afregning konkluderer forlod
    // bunden» kan altså ikke starte ved composer-vækst: der kommer ingen
    // scroll-event. Pilen tændes ikke i drift.
    //
    // HULEN VAR VAGTEN, ikke koden. Testen «pinner når containeren krymper»
    // asserterede kun `top === max` og rørte aldrig `atBottom` — den var grøn
    // selv hvis beslutningen stod forkert. Her måles begge, ved hvert trin.
    //
    // MUTATION: fjern `if (foelgerRef.current) skrivTilBund()` i resize-grenen
    // → rullen bliver stående 100 px over gulvet → fejler.
    const maal = rude(2000, 500) // gulv = 1500; læseren står i bunden
    const { hook } = opsæt(maal, { aktiv: false })
    act(() => { MockRO.alle[0]!.fyr() }) // grundlinje — Chromium fyrer altid én initial callback
    expect(hook.result.current.atBottom).toBe(true)

    // 2. → 3. linje i composeren: to små trin, som den ægte måling.
    maal.saetHoejde(425)
    act(() => { MockRO.alle[0]!.fyr() })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)

    maal.saetHoejde(400)
    act(() => { MockRO.alle[0]!.fyr() })
    expect(maal.top()).toBe(maal.max())
    expect(hook.result.current.atBottom).toBe(true)
  })

  it('når afregningen siger «vi følger», bliver læseren STÅENDE — tolerancen må ikke skrive', () => {
    // MÅLT OG VENDT 20/10-2026 (Bjørn, i den kørende PWA): «fucker scroll hvis
    // du ikk scroller hurtigt forbi sidste assistentsvar — nulstiller scroll
    // tilbage til bunden». Et hjultrin på 4–25 px blev smidt til bunden, mens
    // 26 px blev stående; grænsen lå præcis på FOELG_TAERSKEL_PX.
    //
    // Den gamle kontrakt (porteret fra DSH) krævede at afregningen SKREV når
    // tolerancen var opfyldt. Det gjorde tolerancen til et snap: en læser der
    // bevidst flyttede sig 12 px op blev hentet tilbage. Nu er de to ting
    // skilt — `atBottom` (visningen) beholder tolerancen, men EJERSKABET
    // kræver at man faktisk står på gulvet.
    //
    // MUTATION: skriv igen ubetinget når `vedBunden` → ruden ryger til 1500 → fejler.
    const maal = rude(2000) // gulv = 1500
    const { hook } = opsæt(maal, { aktiv: false })
    act(() => { maal.el.scrollTop = 1480; hook.result.current.onScroll() }) // 20 px op
    act(() => { maal.slut() })
    expect(hook.result.current.atBottom).toBe(true) // visningen: stadig «ved bunden»
    expect(maal.top()).toBe(1480) // …men læseren står hvor han stod
  })

  it('et lille hjultrin (12 px) må ikke smides tilbage til bunden', () => {
    // Bjørns eget måletal: trin 4/8/12/18/22/24/25 px → afstand 0 (smidt til
    // bund), trin 26+ → blev stående. 12 px er midt i det døde område.
    //
    // MUTATION: lad afregn skrive når `vedBunden` (tolerancen) → 12 ≤ 25 →
    // ruden skrives til 1500 → fejler.
    const maal = rude(2000) // gulv = 1500
    const { hook } = opsæt(maal, { aktiv: false })
    act(() => { maal.el.scrollTop = 1488; hook.result.current.onScroll() }) // 12 px op
    act(() => { maal.slut() })
    expect(maal.top()).toBe(1488)
  })

  // ── Efterslæbet: den sidste vækst efter arbejdet slutter ──────────────────
  // Bjørn 25/10-2026 (målt i den kørende PWA): svaret sluttede under folden og
  // måtte hentes med hånden. Årsagen er at bund-forankringen (`overflow-anchor`)
  // kun findes i Chromium — desk ER Chromium, PWA'en er det ikke.
  describe('efterslæb efter arbejdet slutter', () => {
    it('følger den afsluttende vækst når læseren stod i bunden', () => {
      // MUTATION: fjern efterslæbs-effekten → ruden bliver stående 500 → fejler.
      vi.useFakeTimers()
      const maal = rude(1000) // gulv = 500
      const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
      expect(maal.top()).toBe(maal.max())

      act(() => { hook.rerender({ arbejder: false, aktiv: false }) })
      // Pacingen færdiggør svaret, kilder og knapper dukker op — EFTER `aktiv`
      // blev false, så interval-nettet er allerede stoppet her.
      maal.voksTil(1400)
      act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })

      expect(maal.top()).toBe(maal.max())
    })

    it('rører IKKE ruden når læseren havde rullet op', () => {
      // MUTATION: lad efterslæbet skrive direkte (`skrivTilBund()`) i stedet for
      // at melde `indhold` → en læsende bruger rives ned i bunden → fejler.
      vi.useFakeTimers()
      const maal = rude(2000) // gulv = 1500
      const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
      act(() => { maal.el.scrollTop = 1200; hook.result.current.onScroll() })
      act(() => { vi.advanceTimersByTime(SCROLL_SAMPLE_INTERVAL_MS) })
      const skrivninger = maal.antalSkrivninger()

      act(() => { hook.rerender({ arbejder: false, aktiv: false }) })
      maal.voksTil(2400)
      act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })

      expect(maal.top()).toBe(1200)
      // Ingen skrivning overhovedet: ikke bare «endte samme sted».
      expect(maal.antalSkrivninger()).toBe(skrivninger)
    })

    it('følger også når væksten kom EFTER sidste pin men før afslutningen', () => {
      // Dette er fejlen der startede det hele. Interval-nettets kadence er
      // 250 ms, så ved overgangen kan der være vokset indhold siden sidste pin
      // — læseren har ikke rørt hjulet, og i en browser uden `overflow-anchor`
      // flytter væksten ikke ruden. Ejerskabet er stadig «følg».
      //
      // MUTATION: gate efterslæbet på `gulv - top` → læseren står 200 px over
      // gulvet → efterslæbet nægter → ruden bliver stående → fejler.
      vi.useFakeTimers()
      const maal = rude(1000) // gulv = 500, læseren står i bunden
      const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
      maal.voksTil(1200) // vokser uden at nogen melder noget
      expect(maal.top()).toBe(500)

      act(() => { hook.rerender({ arbejder: false, aktiv: false }) })
      act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })

      expect(maal.top()).toBe(maal.max())
    })

    it('er afgrænset — vækst efter sidste prøve følges ikke', () => {
      // MUTATION: gør efterslæbet til et interval i stedet for tre tidspunkter
      // → ruden holdes fanget i bunden i al evighed → fejler.
      vi.useFakeTimers()
      const maal = rude(1000)
      const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
      act(() => { hook.rerender({ arbejder: false, aktiv: false }) })
      maal.voksTil(1400)
      act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })
      const efterEfterslaeb = maal.top()
      expect(efterEfterslaeb).toBe(maal.max())

      // Nu er der ikke mere at følge — ruden skal stå stille.
      maal.voksTil(2000)
      act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
      expect(maal.top()).toBe(efterEfterslaeb)
    })
  })
})

describe('useChatScroll — pacing-fasen holder nettet', () => {
  /**
   * Bjørn 25/10-2026: «det ruller stadig ned bag composer?»
   *
   * Fejlen var ikke efterslæbet — det var gaten. Nettet stoppede da serveren
   * meldte `done`, men paceren skriver svaret ud i flere sekunder EFTER det.
   * I den fase voksede indholdet mens intet holdt bunden, og i PWA'en (uden
   * `overflow-anchor`) rullede svaret ned bag composeren.
   */
  it('følger indhold der vokser efter arbejdet er slut, når paceren skriver', () => {
    // MUTATION: fjern `|| pacer` fra `aktivNu` → ruden bliver stående på 500
    // mens max er 1800 → fejler.
    //
    // Væksten lægges BEVIDST efter efterslæbet (0/120/350 ms). Ellers redder
    // efterslæbet testen, og den ville være grøn uden `pacer` — målt 25/10:
    // første udgave af denne test kørte kun 250 ms og fangede intet.
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
    act(() => { hook.rerender({ arbejder: false, aktiv: false, pacer: true }) })
    act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })
    maal.voksTil(1800)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS) })
    expect(maal.top()).toBe(maal.max())
  })

  it('slipper ruden når paceren melder færdig', () => {
    // MUTATION: ignorér `pacer` i oprydningen (lad nettet køre videre) →
    // ruden følger vækst der aldrig kommer → fejler.
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { arbejder: false, aktiv: false, pacer: true })
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS) })
    act(() => { hook.rerender({ arbejder: false, aktiv: false, pacer: false }) })
    act(() => { vi.advanceTimersByTime(EFTERSLAEB_MS[EFTERSLAEB_MS.length - 1]!) })
    const efterPacing = maal.top()
    expect(efterPacing).toBe(maal.max())

    maal.voksTil(2400)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS * 4) })
    expect(maal.top()).toBe(efterPacing)
  })
})


describe('useChatScroll — glidende bundfølgning (glid)', () => {
  /** Kør n animationsbilleder à 16 ms og returnér scrollTop efter hvert. */
  const billeder = (maal: Maal, n: number) => {
    const spor: number[] = []
    for (let i = 0; i < n; i++) {
      act(() => { vi.advanceTimersByTime(16) })
      spor.push(maal.top())
    }
    return spor
  }

  it('tager en linjehøjdes vækst over flere billeder i stedet for ét hop', () => {
    // MUTATION: lad glidSkridt skrive `m.gulv` direkte → første billede er 1500 → fejler.
    vi.useFakeTimers()
    const maal = rude(1000)
    opsæt(maal, { aktiv: true, glid: true })
    maal.voksTil(1027)
    const spor = billeder(maal, 30)
    expect(maal.el.hasAttribute('data-glid')).toBe(true)
    expect(spor[0]).toBeGreaterThan(500)
    expect(spor[0]).toBeLessThan(maal.max() - 10)
    for (let i = 1; i < spor.length; i++) expect(spor[i]).toBeGreaterThanOrEqual(spor[i - 1]!)
    const skridt = spor.map((v, i) => v - (i ? spor[i - 1]! : 500))
    expect(Math.max(...skridt)).toBeLessThan(14)
    expect(spor[spor.length - 1]).toBe(maal.max())
  })

  it('er slået fra som standard: skriver straks som før', () => {
    vi.useFakeTimers()
    const maal = rude(1000)
    opsæt(maal, { aktiv: true })
    maal.voksTil(1027)
    act(() => { vi.advanceTimersByTime(PIN_INTERVAL_MS) })
    expect(maal.top()).toBe(maal.max())
    expect(maal.el.hasAttribute('data-glid')).toBe(false)
  })

  it('springer i stedet for at glide når afstanden er stor (ny session)', () => {
    vi.useFakeTimers()
    const maal = rude(1000)
    opsæt(maal, { aktiv: true, glid: true })
    maal.voksTil(1000 + GLID_MAKS_PX + 200)
    expect(billeder(maal, 1)[0]).toBe(maal.max())
  })

  it('en læser der ruller op bliver ikke trukket tilbage', () => {
    // MUTATION: fjern `!afventendeRef.current` i løkken → ruden glider tilbage mod gulvet → fejler.
    vi.useFakeTimers()
    const maal = rude(2000)
    const { hook } = opsæt(maal, { aktiv: true, glid: true })
    act(() => { maal.el.scrollTop = 600; hook.result.current.onScroll() })
    maal.voksTil(2100)
    expect(billeder(maal, 20).every((v) => v === 600)).toBe(true)
  })

  it('slipper ankeret igen efter eftersløbet når arbejdet er slut', () => {
    vi.useFakeTimers()
    const maal = rude(1000)
    const { hook } = opsæt(maal, { aktiv: true, glid: true })
    billeder(maal, 2)
    act(() => { hook.rerender({ arbejder: false, aktiv: false, pacer: false, glid: true }) })
    expect(maal.el.hasAttribute('data-glid')).toBe(true)
    act(() => { vi.advanceTimersByTime(GLID_EFTERSLAEB_MS + 100) })
    expect(maal.el.hasAttribute('data-glid')).toBe(false)
  })
})

describe('useChatScroll — pin-start og til-bund glider (22/12-2026)', () => {
  // jsdom har ingen billedtaktet rAF; her drives billederne manuelt (16 ms ad gangen).
  let kø: Array<((t: number) => void) | null> = []
  let tid = 0
  beforeEach(() => {
    kø = []; tid = 0
    vi.stubGlobal('requestAnimationFrame', (cb: (t: number) => void) => { kø.push(cb); return kø.length })
    vi.stubGlobal('cancelAnimationFrame', (id: number) => { kø[id - 1] = null })
  })
  afterEach(() => { vi.unstubAllGlobals() })
  const billede = () => { tid += 16; const nu = kø; kø = []; act(() => { nu.forEach((cb) => cb?.(tid)) }) }

  it('pin-start fra et scrollet-op sted ruller i flere billeder og ender på gulvet — ikke ét spring', () => {
    // MUTATION: lad melder('pin-start') kalde foelgNu() uanset `glid` → første billede står på gulvet → fejler.
    const maal = rude(3000)
    maal.el.scrollTop = 1000
    const { hook } = opsæt(maal, { arbejder: true, aktiv: true, glid: true })
    act(() => { hook.result.current.melder('pin-start') })
    const spor: number[] = []
    for (let i = 0; i < 40; i++) { billede(); spor.push(maal.top()) }
    // Første billede sætter kun startstidspunktet; fra det andet glider den.
    expect(spor[1]).toBeGreaterThan(1000)
    expect(spor[1]).toBeLessThan(maal.max())
    for (let i = 1; i < spor.length; i++) expect(spor[i]).toBeGreaterThanOrEqual(spor[i - 1]!)
    expect(Math.max(...spor.map((v, i) => v - (i ? spor[i - 1]! : 1000)))).toBeLessThan(400)
    expect(spor[spor.length - 1]).toBe(maal.max())
  })

  it('en afstand over loftet er en ny samtale og springes', () => {
    const maal = rude(20000)
    maal.el.scrollTop = 100
    const { hook } = opsæt(maal, { arbejder: true, aktiv: true, glid: true })
    act(() => { hook.result.current.melder('pin-start') })
    expect(maal.top()).toBe(maal.max())
  })

  it('ny-session springer altid — der er intet at glide fra', () => {
    const maal = rude(3000)
    maal.el.scrollTop = 1000
    const { hook } = opsæt(maal, { glid: true })
    act(() => { hook.result.current.melder('ny-session') })
    expect(maal.top()).toBe(maal.max())
  })

  it('uden glid er pin-start uændret: straks på gulvet', () => {
    const maal = rude(3000)
    maal.el.scrollTop = 1000
    const { hook } = opsæt(maal, { arbejder: true, aktiv: true })
    act(() => { hook.result.current.melder('pin-start') })
    expect(maal.top()).toBe(maal.max())
  })

  it('en læser der ruller midt i glidningen stopper den', () => {
    // MUTATION: fjern `if (flyttet) stopPinGlid()` → glidningen trækker hende tilbage → fejler.
    const maal = rude(3000)
    maal.el.scrollTop = 1000
    const { hook } = opsæt(maal, { arbejder: true, aktiv: true, glid: true })
    act(() => { hook.result.current.melder('pin-start') })
    billede(); billede()
    act(() => { maal.el.scrollTop = 200; hook.result.current.onScroll() })
    const staar = maal.top()
    for (let i = 0; i < 30; i++) billede()
    expect(maal.top()).toBe(staar)
  })
})
