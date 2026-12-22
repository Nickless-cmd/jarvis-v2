import { useEffect, useMemo, useRef } from 'react'
import { Animated, Easing } from 'react-native'
import { useReducedMotion } from './useReducedMotion'

/**
 * Fladens ankomst (22/12-2026, Bjørn: «widget'en dumper ind … det skal glide som i desk»).
 *
 * Desks `.flade-ankomst` (chat-reading.css): 180 ms ease-out, fader ind og glider de sidste 10 px op, bundet til at
 * fladen LANDER — ikke til hver gentegning. Reduceret bevægelse: kun synlighed.
 *
 * Her animeres kun en flade der dukker op LIVE (værtsbeskeden streamer ved montering). En gemt besked, en genindlæsning
 * og overgangen fra levende til gemt række (en ny instans) står straks på fuld opacitet — ellers ville hver gammel
 * flade blinke ind når tråden åbnes, og den netop landede flade ville blinke igen ved afleveringen.
 */
export const FLADE_ANKOMST_MS = 180
export const FLADE_ANKOMST_PX = 10

/** Flader der allerede har glidet ind, på deres kode. Den gemte besked afløses ~1 s senere af serverens version (ny række,
 *  samme flade) — den skal ikke blinke ind en gang til. */
const animerede = new Set<string>()
/** Kun til test. */
export function nulstilAnimerede() { animerede.clear() }

export function useFladeAnkomst(live: boolean, harSpec: boolean, noegle = '') {
  const reduced = useReducedMotion()
  // Startværdien afgøres ÉN gang, ved montering: live → usynlig til fladen lander, ellers fuldt synlig.
  const start = useRef(live && !(noegle && animerede.has(noegle)))
  const opacity = useMemo(() => new Animated.Value(start.current ? 0 : 1), [])
  const glid = useMemo(() => new Animated.Value(start.current && !reduced ? FLADE_ANKOMST_PX : 0), []) // eslint-disable-line react-hooks/exhaustive-deps
  const kørt = useRef(!start.current)
  useEffect(() => {
    if (kørt.current || !harSpec) return
    kørt.current = true
    if (noegle) animerede.add(noegle)
    Animated.parallel([
      Animated.timing(opacity, { toValue: 1, duration: FLADE_ANKOMST_MS, easing: Easing.out(Easing.quad), useNativeDriver: true }),
      Animated.timing(glid, { toValue: 0, duration: FLADE_ANKOMST_MS, easing: Easing.out(Easing.quad), useNativeDriver: true }),
    ]).start()
  }, [harSpec, opacity, glid])
  return { opacity, transform: [{ translateY: glid }] }
}
