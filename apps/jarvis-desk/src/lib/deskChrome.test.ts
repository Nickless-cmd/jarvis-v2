import { describe, expect, it } from 'vitest'
import { DESK_CHROME } from './deskChrome'

describe('DESK_CHROME', () => {
  it('keeps peak warning visible while obsolete header chrome stays hidden', () => {
    expect(DESK_CHROME.peakBadge).toBe(true)
    expect(DESK_CHROME.headerGit).toBe(false)
    expect(DESK_CHROME.headerHealth).toBe(false)
    expect(DESK_CHROME.headerConnection).toBe(false)
  })
})
