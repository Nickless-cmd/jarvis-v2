import { expect, it, vi } from 'vitest'
vi.mock('electron', () => ({ nativeImage: {} }))
import { trayPresentation } from './trayActivity'

it('retains the attention dot and details during work, and returns to a steady idle icon', () => {
  const data = { runs: 1, autonomous: 1, agents: 2, uncertain: false }
  expect(trayPresentation(data, true)).toEqual({
    spinning: false, tooltip: 'J.A.R.V.I.S. vil dig noget · 1 samtale · 1 autonom tur · 2 agenter',
  })
  expect(trayPresentation(data, false).spinning).toBe(true)
  expect(trayPresentation(null, false)).toEqual({ spinning: false, tooltip: 'J.A.R.V.I.S.' })
  expect(trayPresentation({ runs: 0, autonomous: 0, agents: 0, uncertain: true }, false))
    .toEqual({ spinning: false, tooltip: 'J.A.R.V.I.S. · status uafklaret' })
})
