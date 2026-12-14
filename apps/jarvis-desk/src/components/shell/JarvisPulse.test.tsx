/**
 * Header-mærket skal følge brugerens farvepalette.
 *
 * Bjørn 25/10-2026: «animationen i header bør skifte farve til den valgte
 * farve-palette brugeren har valgt … det gør alt andet».
 *
 * Målt før rettelsen: `.jarvis-pulse` havde `color: #49c9b8` hardkodet, mens
 * resten af fladen læser `--accent` fra tokens.css' seks accentfamilier
 * (gron, teal, lilla, rav, bla, rose). Mærket var altså det ENESTE i headeren
 * der ikke flyttede sig når man skiftede palette.
 *
 * Testen læser CSS-filen direkte. Det er den ærlige måling her: jsdom anvender
 * ikke eksterne stylesheets, så en render-test ville måle intet — den ville
 * være grøn uanset hvilken farve der stod i filen.
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const css = readFileSync(join(__dirname, 'JarvisPulse.css'), 'utf8')

describe('header-mærkets farve', () => {
  it('binder farven til --accent i stedet for en hardkodet teal', () => {
    expect(css).toMatch(/\.jarvis-pulse \{[^}]*color: var\(--accent, #49c9b8\)/)
  })

  it('falder ikke tilbage til den rene teal-tildeling', () => {
    // Den gamle form bandt mærket til teal uanset palette. Kommer den igen,
    // står headeren og resten af fladen i to forskellige farver.
    expect(css).not.toMatch(/\.jarvis-pulse \{[^}]*color: #49c9b8/)
  })

  it('beholder fejlfarven som sit eget semantiske signal', () => {
    // Fejl er ikke en palette-ting — den skal blive rød uanset accentvalg.
    expect(css).toMatch(/\.jarvis-pulse\.is-error \{ color: var\(--error-fg/)
  })
})

describe('mærkets bjælker er HTML, ikke SVG (2/12-2026: SVG-transform gav layout hver frame)', () => {
  it('JarvisRing rendrer tre HTML-bjælker og intet SVG', async () => {
    const { render } = await import('@testing-library/react')
    const { JarvisRing } = await import('./JarvisRing')
    const { container } = render(<JarvisRing size={16} spinning />)
    expect(container.querySelectorAll('.jarvis-bars > i')).toHaveLength(3)
    expect(container.querySelector('svg')).toBeNull()
    expect(container.querySelector('rect')).toBeNull()
    expect((container.querySelector('.jarvis-bars') as HTMLElement).style.width).toBe('16px')
    expect(container.querySelector('.jarvis-pulse')?.className).toContain('is-working')
  })

  it('animationen sidder på HTML-bjælkerne og aldrig på rect; will-change kun mens mærket arbejder', () => {
    expect(css).toMatch(/\.jarvis-pulse\.is-working \.jarvis-bars i \{[^}]*will-change: transform;[^}]*animation: jarvis-puls/)
    expect(css).not.toMatch(/\.jarvis-pulse[^{]*rect[^{]*\{[^}]*animation/)
    expect(css).not.toMatch(/\.jarvis-pulse \.jarvis-bars i \{[^}]*will-change/)   // ikke på et stillestående mærke
    expect(css).toMatch(/prefers-reduced-motion: reduce\) \{ \.jarvis-pulse\.is-working \.jarvis-bars i \{ animation: none/)
  })

  it('geometrien er viewBox-enhederne som procenter (samme mærke som før)', () => {
    expect(css).toMatch(/i:nth-child\(1\) \{ left: 15%; width: 19%; top: 32%;\s+height: 36%; \}/)
    expect(css).toMatch(/i:nth-child\(2\) \{ left: 41%; width: 19%; top: 19\.5%; height: 61%; \}/)
    expect(css).toMatch(/i:nth-child(\(3\)) \{ left: 67%; width: 19%; top: 30\.5%; height: 39%; \}/)
  })
})
