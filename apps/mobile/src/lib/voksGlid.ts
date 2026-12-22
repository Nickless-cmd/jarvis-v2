import { useCallback, useRef } from 'react'

/**
 * Glidende vækst i bunden af tråden (22/12-2026).
 *
 * MÅLT på telefonen (S24, 0.2.213, skærmoptagelse billede for billede): trådens liste er
 * `inverted`, så bunden er forankret på offset 0. Når den nyeste række vokser — en ny tekstlinje,
 * en ny «Tænker»-række, en ny rundelinje — rykker ALT ældre indhold op med deltaet i ét billede:
 * 39 px (én linjehøjde) hvert 70–150 ms under svaret, 45–126 px i ét billede når strukturen skifter.
 * Rendering er ikke problemet (99. percentil 13 ms); det er selve spring-mønstret.
 */

/** Større vækst end dette er en ny samtale/indlæsning/fold, ikke en tekstlinje — den springes. */
export const GLID_MAX_PX = 700
/** Under dette er det sub-pixel-støj. */
export const GLID_MIN_PX = 2
/** Mere end dette fra bunden = læseren har scrollet op; så rører vi intet. */
export const GLID_BUND_TAERSKEL_PX = 4

/**
 * Bundfølger til den inverterede tråd.
 *
 * To veje blev målt og forkastet (22/12-2026, S24, skærmoptagelse billede for billede):
 *  - `translateY`-modvægt: glider, men et ENKELT-BILLEDES blip — layoutet springer, transformen virker først næste billede.
 *  - rAF-løkke med absolutte `scrollToOffset`-skrivninger: racer mod MVCP (Android lægger væksten til offset, mens JS
 *    skriver et ældre tal oveni) og giver et lille hop pr. vækst.
 *
 * Det der står: listen har `maintainVisibleContentPosition` — Android kompenserer i selve layoutpasset, så det ældre
 * indhold ALDRIG rykker, og det der vokser i bunden ligger et øjeblik under kanten. Herfra beder vi den native
 * `scrollToOffset(0, animated: true)` om at rulle blødt til bunden. Intet JS pr. billede, ingen race.
 *
 * Læseren: rører hun listen (`onScrollBeginDrag`), følger vi ikke mere, og MVCP holder hendes visning stille mens der
 * kommer nyt. Står hun i bunden igen, følger vi videre.
 */
/** Vækst fra dette og op er en LANDING (svaret, en flade, et kodeblok) og glider på en tidskonstant; mindre er et linjetrin. */
export const GLID_STOR_PX = 60
/** Længere end dette fra bunden er en ny samtale/indlæsning: jump i stedet for at glide. */
export const PIN_GLID_MAKS_PX = 6000
/** Tidskonstanten for landingen — lidt blødere end desks 70 ms: på telefonen står den over ~300 px ad gangen. */
export const GLID_LANDING_TAU_MS = 90

export function useBundFoelger(
  /** Rul til `offset` (0 = bunden). `animeret` = native smooth scroll; ellers et øjeblikkeligt skriv. */
  scrollTil: (offset: number, animeret: boolean) => void,
  slaaetFra: boolean,
) {
  const forrige = useRef(0)
  const foelger = useRef(true)
  const rest = useRef(0)
  const raf = useRef<number | null>(null)
  const sidste = useRef(0)

  const stop = useCallback(() => {
    if (raf.current !== null) { cancelAnimationFrame(raf.current); raf.current = null }
    rest.current = 0
    sidste.current = 0
  }, [])

  const tik = useCallback((nu: number) => {
    const dt = Math.min(64, Math.max(1, nu - (sidste.current || nu - 16)))
    sidste.current = nu
    const skridt = Math.max(1, rest.current * (1 - Math.exp(-dt / GLID_LANDING_TAU_MS)))
    rest.current = rest.current - skridt <= 0.5 ? 0 : rest.current - skridt
    scrollTil(rest.current, false)
    if (rest.current > 0) raf.current = requestAnimationFrame(tik)
    else { raf.current = null; sidste.current = 0 }
  }, [scrollTil])

  /** `mvcpAktiv`: er MVCP slået fra (fold, turens slut), kompenserer listen ikke, og der er intet at følge. */
  const maaltHoejde = useCallback((hoejde: number, mvcpAktiv = true) => {
    const foer = forrige.current
    forrige.current = hoejde
    if (!foelger.current || !foer || !mvcpAktiv) return
    const d = hoejde - foer
    if (d < GLID_MIN_PX) return
    // Meget stor vækst er en ny samtale/indlæsning, og reduceret bevægelse vil ikke have glid: spring til bunden.
    if (slaaetFra || d > GLID_MAX_PX) { stop(); scrollTil(0, false); return }
    // En LANDING glider på en tidskonstant (JS-løkke, absolutte skrivninger); et linjetrin tager den native rulning.
    // Mens en landing glider lægges ny vækst blot oven i resten (MVCP har allerede lagt den til offset).
    if (d >= GLID_STOR_PX || raf.current !== null) {
      rest.current += d
      if (raf.current === null) raf.current = requestAnimationFrame(tik)
      return
    }
    scrollTil(0, true)
  }, [scrollTil, slaaetFra, stop, tik])

  /**
   * Glid til bunden FRA en kendt position (`offset` = afstand fra bunden): «dit eget svar begynder» og til-bund-pilen.
   * Samme nedtrapning som en landing — i stedet for den native rulning, der tog ~400 px på tre billeder (målt 22/12-2026).
   */
  const glidFra = useCallback((offset: number) => {
    foelger.current = true
    if (offset <= 1) { stop(); return }
    if (slaaetFra || offset > PIN_GLID_MAKS_PX) { stop(); scrollTil(0, false); return }
    rest.current = offset
    if (raf.current === null) raf.current = requestAnimationFrame(tik)
  }, [scrollTil, slaaetFra, stop, tik])

  const laeserRoerer = useCallback(() => { foelger.current = false; stop() }, [stop])
  const offsetMaalt = useCallback((offsetFraBund: number) => {
    if (offsetFraBund <= GLID_BUND_TAERSKEL_PX) foelger.current = true
  }, [])
  const nulstil = useCallback(() => { stop(); forrige.current = 0; foelger.current = true }, [stop])

  return { maaltHoejde, laeserRoerer, offsetMaalt, nulstil, glidFra }
}
