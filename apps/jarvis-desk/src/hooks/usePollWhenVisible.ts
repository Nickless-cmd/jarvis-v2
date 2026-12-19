import { useEffect, useRef, useState } from 'react'

/** Poll en async-fetcher KUN mens fanen faktisk er synlig (Bjørn 2026-06-23: Jarvis Mind
 *  må ikke hamre backenden konstant som det gamle MC). Polling pauser når:
 *   - komponenten er unmounted (anden zone/fane valgt), eller
 *   - browser-tab'en/vinduet er skjult (document.visibilityState === 'hidden').
 *  Henter straks ved (gen)synlighed, så data er friske når du kigger.
 *
 *  `enabled=false` slår polling helt fra (fx inaktiv fane i sub-navbaren). */
export function usePollWhenVisible<T>(
  fetcher: () => Promise<T>,
  intervalMs: number,
  enabled = true,
  identity?: string,
): { data: T | null; loading: boolean; error: string | null; updatedAt: number | null; refresh: () => void } {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(false)
  const [updatedAt, setUpdatedAt] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const runRef = useRef<() => void>(() => {})
  const identityRef = useRef(identity)

  // KRITISK (Bjørn 2026-06-23): hold fetcheren i en ref, så effekten IKKE afhænger af dens
  // identitet. Ellers river hver forælder-re-render (fx den konstante live-puls) poll'en ned
  // før fetch'en fuldfører → data sættes aldrig → evig "Henter…". Nu kører poll-cyklussen
  // stabilt; fetcherRef bruges altid med den nyeste closure.
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  useEffect(() => {
    if (identityRef.current !== identity) {
      identityRef.current = identity
      setData(null)
      setError(null)
      setUpdatedAt(null)
      setLoading(false)
    }
    if (!enabled) return
    let alive = true
    let timer: ReturnType<typeof setInterval> | null = null
    let inFlight = false
    let pending = false

    const poll = async (forced = false) => {
      if (document.visibilityState === 'hidden') return
      if (inFlight) { if (forced) pending = true; return }
      pending = false
      inFlight = true
      setLoading(true)
      try {
        const r = await fetcherRef.current()
        if (alive) { setData(r); setUpdatedAt(Date.now()); setError(null) }
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : 'fetch-fejl')
      } finally {
        inFlight = false
        if (alive) {
          setLoading(false)
          if (pending) { pending = false; void poll() }
        }
      }
    }

    const run = () => { void poll(true) }
    runRef.current = run
    void poll()                                  // straks ved mount/aktivering
    timer = setInterval(() => { void poll() }, intervalMs)
    const onVis = () => { if (document.visibilityState === 'visible') void poll(true) }
    document.addEventListener('visibilitychange', onVis)

    return () => {
      alive = false
      if (runRef.current === run) runRef.current = () => {}
      if (timer) clearInterval(timer)
      document.removeEventListener('visibilitychange', onVis)
    }
    // IKKE fetcher i deps — kun det der faktisk skal genstarte poll-cyklussen.
  }, [intervalMs, enabled, identity])

  return { data, loading, error, updatedAt, refresh: () => runRef.current() }
}
