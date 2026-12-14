import { useEffect, useRef, type RefObject } from 'react'

/**
 * Øverst i transcripten: de ældre beskeder der ikke er monteret (`lib/vindueretHistorik.ts`). Rulles man op mod dem, hentes de ind automatisk
 * (IntersectionObserver med 800 px luft); knappen er til tastatur, til miljøer uden IntersectionObserver og til at gøre det synligt at der ER mere.
 */
export function VisAeldre({ skjulte, onVis, containerRef }: {
  skjulte: number
  onVis: () => void
  containerRef: RefObject<HTMLElement | null>
}) {
  const ref = useRef<HTMLDivElement>(null)
  // Efter hver udvidelse armeres observeren igen (`skjulte` ændres), så den ikke kun fyrer én gang.
  useEffect(() => {
    const el = ref.current
    if (!el || skjulte <= 0 || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver((poster) => {
      if (poster.some((p) => p.isIntersecting)) onVis()
    }, { root: containerRef.current, rootMargin: '800px 0px 0px 0px' })
    io.observe(el)
    return () => io.disconnect()
  }, [skjulte, onVis, containerRef])
  if (skjulte <= 0) return null
  return (
    <div ref={ref} className="vis-aeldre" data-testid="vis-aeldre">
      <button type="button" className="vis-aeldre-knap" onClick={onVis}>
        Vis ældre beskeder ({skjulte})
      </button>
    </div>
  )
}
