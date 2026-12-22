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
export function useBundFoelger(
  scrollTilBund: (animeret: boolean) => void,
  slaaetFra: boolean,
) {
  const forrige = useRef(0)
  const foelger = useRef(true)

  /** `mvcpAktiv`: er MVCP slået fra (fold, turens slut), kompenserer listen ikke, og der er intet at følge. */
  const maaltHoejde = useCallback((hoejde: number, mvcpAktiv = true) => {
    const foer = forrige.current
    forrige.current = hoejde
    if (!foelger.current || !foer || !mvcpAktiv) return
    const d = hoejde - foer
    if (d < GLID_MIN_PX) return
    // Meget stor vækst er en ny samtale/indlæsning: spring til bunden i stedet for at rulle.
    scrollTilBund(!slaaetFra && d <= GLID_MAX_PX)
  }, [scrollTilBund, slaaetFra])

  const laeserRoerer = useCallback(() => { foelger.current = false }, [])
  const offsetMaalt = useCallback((offsetFraBund: number) => {
    if (offsetFraBund <= GLID_BUND_TAERSKEL_PX) foelger.current = true
  }, [])
  const nulstil = useCallback(() => { forrige.current = 0; foelger.current = true }, [])

  return { maaltHoejde, laeserRoerer, offsetMaalt, nulstil }
}
