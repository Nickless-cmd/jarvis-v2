/**
 * Takten i Puls-mærket. Bjørn 20/9-2026: «animationen i systray, header og
 * livenessindikatoren bevæger sig meget langsomt… skru lidt op».
 *
 * Det der kan rådne her, er ikke tallet i sig selv — det er at de TO steder
 * glider fra hinanden. Mærket på skærmen animeres af CSS, bakkens af en timer
 * i hovedprocessen, og bruger man forskellige takter, pulser de to udgaver af
 * det samme mærke i utakt på samme skærm.
 */
import { describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Tray } from 'electron'
import { TrayActivity } from '../../electron/trayActivity'

vi.mock('electron', () => ({
  nativeImage: { createFromPath: (path: string) => ({ path, resize() { return this } }) },
}))

const css = readFileSync(join(__dirname, '..', 'components', 'shell', 'JarvisPulse.css'), 'utf8')

const sekunder = (s: string) => Number(/jarvis-puls\s+([\d.]+)s/.exec(s)?.[1])

describe('Puls-takten', () => {
  it('skærmen pulser hurtigere end de oprindelige fire sekunder', () => {
    expect(sekunder(css)).toBeLessThanOrEqual(2)
    expect(sekunder(css)).toBeGreaterThan(0.5)  // et blink er ikke en puls
  })

  it('bakken og skærmen har SAMME omløbstid', () => {
    // Mål det faktiske billedskift i TrayActivity, også når timeren flyttes.
    vi.useFakeTimers()
    const setImage = vi.fn()
    const tray = { setImage, setToolTip: vi.fn() } as unknown as Tray
    const activity = new TrayActivity(() => tray)
    try {
      activity.setActivity({ runs: 1, autonomous: 0, agents: 0, uncertain: false })
      const first = setImage.mock.calls[0]?.[0].path
      expect(first).toMatch(/tray-rot-00\.png$/)
      vi.advanceTimersByTime(sekunder(css) * 1000 - 1)
      expect(setImage.mock.calls.length).toBeGreaterThan(1)
      expect(setImage.mock.calls.slice(1).some(([image]) => image.path === first)).toBe(false)
      setImage.mockClear()
      vi.advanceTimersByTime(1)
      expect(setImage.mock.calls[0]?.[0].path).toBe(first)
    } finally {
      activity.reset()
      vi.useRealTimers()
    }
  })

  it('de tre bjælker er stadig forskudt — ellers er det et blink, ikke en bølge', () => {
    // Formen er `calc(var(--fase, 0ms) - 0.22s)` siden 30/9-2026, hvor mærket
    // blev pinnet til dokument-tid (spec punkt 8). `--fase` er HVOR i omløbet
    // mærket står; forskydningen her er bølgen GENNEM mærket. To forskellige
    // ting, og det er kun den anden denne vagt handler om — derfor matches
    // tallet uanset om det står alene eller i en calc.
    const forskydninger = [...css.matchAll(/animation-delay:[^;]*?-\s*([\d.]+)s/g)]
      .map((m) => Number(m[1]))
    expect(forskydninger).toHaveLength(2)
    const [en, to] = forskydninger as [number, number]
    expect(to).toBeGreaterThan(en)
    // Forskydningen skal følge med takten, ikke stå fast i sekunder.
    expect(to / sekunder(css)).toBeLessThan(0.5)
  })

  it('stille for den der har bedt om mindre bevægelse', () => {
    expect(css).toMatch(/prefers-reduced-motion/)
  })
})
