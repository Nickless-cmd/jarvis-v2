/** Client-owned freshness: a connected socket alone does not prove fresh data. */
export function observeWidgetFreshness(seconds: number, onStale: (stale: boolean) => void) {
  const delay = Math.max(5, Math.min(300, Number.isFinite(seconds) ? seconds : 20)) * 1000
  let stopped = false
  const arm = () => setTimeout(() => { if (!stopped) onStale(true) }, delay)
  let timer = arm()
  const touch = () => {
    if (stopped) return
    clearTimeout(timer)
    onStale(false)
    timer = arm()
  }
  return {
    touch,
    status: (state: 'forbundet' | 'afbrudt') => {
      if (stopped || state !== 'afbrudt') return
      clearTimeout(timer)
      onStale(true)
    },
    stop: () => { stopped = true; clearTimeout(timer) },
  }
}
