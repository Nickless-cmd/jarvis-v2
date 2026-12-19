/** Central registry over aktive live-abonnementer (acceptraekke 49).
 *
 *  `streamWidgetLive` registrerer hvert abonnement her; logout / bruger-skift
 *  kalder `stopAllLiveSubscriptions()` og aborterer dem alle, saa ingen
 *  forbindelse overlever den session der aabnede den. Samme fil i desk og mobil. */
const aktive = new Set<() => void>()

/** Registrer en abort-funktion. Returnerer en afmelding. */
export function registerLiveSubscription(abort: () => void): () => void {
  aktive.add(abort)
  return () => { aktive.delete(abort) }
}

/** Abortér ALLE aktive abonnementer. Returnerer antal aborterede. */
export function stopAllLiveSubscriptions(): number {
  const alle = [...aktive]
  aktive.clear()
  for (const abort of alle) {
    try { abort() } catch { /* ét fejlende abort maa ikke staa i vejen for resten */ }
  }
  return alle.length
}

export function activeLiveSubscriptionCount(): number {
  return aktive.size
}
