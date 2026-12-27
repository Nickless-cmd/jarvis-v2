import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const css = readFileSync(join(__dirname, 'greeting.css'), 'utf8')
const regel = (sel: string) =>
  css.match(new RegExp(`\\${sel}\\s*\\{([^}]*)\\}`))?.[1] ?? ''

describe('companion-hilsen (Desk/PWA)', () => {
  // Bjørns valg 27/12-2026 efter demoen: venstrestillet, mint #84ecd0,
  // luft — spejlet fra mobilens GreetingHero. Centreret dashboard-ro
  // må ikke snige sig tilbage.
  it('er venstrestillet med demoens mint, ikke centreret', () => {
    expect(regel('.greeting-hero')).toMatch(/--companion-mint:\s*#84ecd0/)
    expect(regel('.greeting-hero')).toMatch(/text-align:\s*left/)
    expect(regel('.greeting-top')).toMatch(/text-align:\s*left/)
    expect(css).not.toMatch(/text-align:\s*center/)
    expect(css).not.toMatch(/justify-content:\s*center/)
    expect(regel('.greeting-hero')).not.toMatch(/align-items:\s*center/)
  })

  it('bærer mint som streg over hilsenen — ingen glyph/ring', () => {
    expect(regel('.greeting-top::before')).toMatch(/background:\s*var\(--companion-mint\)/)
  })

  it('giver hilsenen luft og mobilens størrelse', () => {
    expect(regel('.greeting-hero')).toMatch(/gap:\s*26px/)
    expect(regel('.greeting-hello')).toMatch(/clamp\(28px/)
    expect(regel('.greeting-line')).toMatch(/font-size:\s*16px/)
  })

  it('styler startforslag som venstrestillede chips', () => {
    expect(regel('.greeting-starters')).toMatch(/justify-content:\s*flex-start/)
    expect(regel('.greeting-starter')).toMatch(/border-radius:\s*var\(--radius-pill\)/)
    expect(regel('.greeting-connectors-row')).toMatch(/justify-content:\s*flex-start/)
  })

  it('bruger aldrig mint som tekstfarve (kontrast på lys flade)', () => {
    expect(css).not.toMatch(/(^|[^-])color:\s*var\(--companion-mint\)/)
    expect(css).not.toMatch(/(^|[^-])color:\s*#84ecd0/)
  })
})
