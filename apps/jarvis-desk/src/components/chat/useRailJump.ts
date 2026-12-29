import { useEffect, useRef, type RefObject } from 'react'

/** Et spring til en ældre besked kan kræve både et større vindue og
 * eftermåling, når Chromium erstatter content-visibility's anslåede højder.
 * Et nyt spring, sessionsskift eller brugerens eget rul har altid forrang. */
export function useRailJump(
  containerRef: RefObject<HTMLElement | null>,
  sikrRendering?: (id: string) => boolean,
) {
  const afbryd = useRef<(() => void) | null>(null)
  useEffect(() => () => afbryd.current?.(), [])

  return (id: string) => {
    afbryd.current?.()
    const c = containerRef.current
    if (!c) return
    const find = () => c.querySelector<HTMLElement>(`[data-rail-id="${CSS.escape(id)}"]`)
    const direkte = find()
    if (!direkte && !sikrRendering?.(id)) return

    const signaler = new AbortController()
    const { signal } = signaler
    let frame = 0
    const stop = () => {
      signaler.abort()
      observer?.disconnect()
      cancelAnimationFrame(frame)
      window.clearTimeout(frist)
      afbryd.current = null
    }
    const frist = window.setTimeout(stop, 2500)
    afbryd.current = stop
    for (const event of ['pointerdown', 'touchstart', 'wheel', 'keydown']) {
      document.addEventListener(event, stop, { capture: true, passive: true, signal })
    }

    const vis = (el: HTMLElement) => {
      observer?.disconnect()
      const instant = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      // VisAeldre kan samtidig montere flere rækker ovenover. Giv layoutet
      // nogle få billeder til at falde på plads, uden at låse rullepositionen.
      let resterende = 24
      let stabile = 0
      const mål = () => {
        if (signal.aborted || !c.contains(el)) return
        const afstand = el.getBoundingClientRect().top - c.getBoundingClientRect().top
        if (Math.abs(afstand) > 1) {
          const før = c.scrollTop
          c.scrollTop += afstand
          if (før === c.scrollTop) return stop() // allerede ved toppen eller bunden
          stabile = 0
        } else stabile++
        if (--resterende === 0 || stabile >= 5) stop()
        else frame = requestAnimationFrame(mål)
      }
      el.scrollIntoView({ behavior: instant ? 'instant' : 'smooth', block: 'start' })
      if (instant) frame = requestAnimationFrame(mål)
      else c.addEventListener('scrollend', () => { frame = requestAnimationFrame(mål) }, { once: true, signal })
    }
    const vent = () => {
      const el = find()
      if (el) vis(el)
    }
    const observer = direkte ? null : new MutationObserver(vent)
    if (direkte) return vis(direkte)
    observer?.observe(c, { childList: true, subtree: true })
    vent()
  }
}
