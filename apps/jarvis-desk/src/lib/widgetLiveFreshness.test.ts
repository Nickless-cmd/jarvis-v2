import { afterEach, describe, expect, it, vi } from 'vitest'
import { observeWidgetFreshness as desk } from './widgetLiveFreshness'
import { observeWidgetFreshness as mobile } from '../../../mobile/src/lib/widgetLiveFreshness'

afterEach(() => vi.useRealTimers())
for (const [name, observe] of [['desk', desk], ['mobile', mobile]] as const) {
  describe(name, () => {
    it('marks silent streams stale, keeps reconnect stale until a frame, and recovers', () => {
      vi.useFakeTimers()
      const report = vi.fn()
      const watch = observe(20, report)
      expect(report).not.toHaveBeenCalled() // reopening cannot assert that retained data is fresh
      vi.advanceTimersByTime(20_001)
      expect(report).toHaveBeenLastCalledWith(true)
      watch.status('forbundet')
      expect(report).toHaveBeenLastCalledWith(true)
      watch.touch()
      expect(report).toHaveBeenLastCalledWith(false)
      vi.advanceTimersByTime(15_000)
      watch.touch()
      vi.advanceTimersByTime(15_000)
      expect(report).toHaveBeenLastCalledWith(false)
      watch.status('afbrudt')
      expect(report).toHaveBeenLastCalledWith(true)
      watch.stop()
      const count = report.mock.calls.length
      watch.touch(); watch.status('afbrudt'); vi.advanceTimersByTime(30_000)
      expect(report).toHaveBeenCalledTimes(count)
    })
  })
}
