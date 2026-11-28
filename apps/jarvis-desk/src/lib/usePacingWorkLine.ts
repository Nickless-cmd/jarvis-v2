import { useEffect, useState } from 'react'

/**
 * Skjul først arbejdslinjen når en syntese faktisk har pacet længe nok til,
 * at et skift kan nå at opleves. Korte synteser når derfor aldrig at blinke
 * linjen væk. Linjen afmonteres ikke; dens ur og lokale fold-state lever videre.
 */
export function usePacingWorkLine(pacing: boolean, runId?: string | null, delayMs = 420): boolean {
  const [hidden, setHidden] = useState(false)

  // Tærsklen gælder BEGGE veje (målt 28/11-2026).
  //
  // Her stod `setHidden(false)` ubetinget først. Det nulstillede linjen til
  // synlig i SAMME frame som paceren indhentede — og under delta-ankomst
  // indhenter paceren i pausen mellem to deltas. Målt i Chromium: gaten slap
  // ved 120 ms, linjen fadede ind og stod fuldt synlig (o=1,00) gennem resten
  // af syntesen, mens 420 ms-timeren aldrig fik lov at fyre.
  //
  // Nu kræver BÅDE skjul og visning at tilstanden har holdt sig i `delayMs`.
  // En pause mellem to deltas er kortere end tærsklen, så linjen bliver
  // skjult igennem hele syntesen og vender først tilbage når pacen faktisk er
  // slut. Korte synteser når stadig ikke at blinke linjen væk.
  useEffect(() => {
    const timer = window.setTimeout(() => setHidden(pacing), delayMs)
    return () => window.clearTimeout(timer)
  }, [pacing, runId, delayMs])

  return hidden
}
