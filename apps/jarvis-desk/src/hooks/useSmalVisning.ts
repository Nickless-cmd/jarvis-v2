import { useEffect, useState } from 'react'

/** Samme grænse som resten af desk's mobil-visning (sidebar, WebSidebarFrame, 600 px). */
export const SMAL_VISNING_QUERY = '(max-width: 600px)'

/** Er vinduet så smalt at det er «mobil-visning» (PWA på telefon, smalt vindue)? */
export function useSmalVisning(): boolean {
  const laes = () => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(SMAL_VISNING_QUERY).matches
  const [smal, setSmal] = useState(laes)
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return
    const q = window.matchMedia(SMAL_VISNING_QUERY)
    const paa = () => setSmal(q.matches)
    paa()
    q.addEventListener('change', paa)
    return () => q.removeEventListener('change', paa)
  }, [])
  return smal
}
