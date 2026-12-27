/** Listen for a waiting build. It stays idle until the user chooses to reload. */
export function registerPwa(onWaiting: (worker: ServiceWorker) => void): () => void {
  if (!__WEB_BUILD__ || !('serviceWorker' in navigator)) return () => {}
  let live = true
  let registration: ServiceWorkerRegistration | undefined
  // Ved første installation kan den nye worker kort stå i waiting før
  // automatisk aktivering. Kun en afløser for en anden aktiv worker skal
  // tilbydes. Sidens controller kan stadig være null ved en reel opdatering.
  const waiting = () => {
    if (!live || !registration) return
    const { active, waiting: next } = registration
    if (active && next && active !== next) onWaiting(next)
  }
  const onVisibility = () => { if (document.visibilityState === 'visible') void registration?.update().catch(() => {}) }
  void navigator.serviceWorker.register('/sw.js', { scope: '/' }).then((reg) => {
    if (!live) return
    registration = reg
    waiting()
    reg.addEventListener('updatefound', () => {
      const installing = reg.installing
      installing?.addEventListener('statechange', waiting)
    })
  }).catch(() => {})
  document.addEventListener('visibilitychange', onVisibility)
  return () => { live = false; document.removeEventListener('visibilitychange', onVisibility) }
}
