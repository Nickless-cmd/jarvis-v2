/**
 * Højde-scriptets luft-tillæg (2/12-2026).
 *
 * Widget-dokumentet har 12 px luft hele vejen rundt, så dets mål skal lægge 24
 * til. En `html`-flade er pakket UDEN luft — lægger den 24 til alligevel, bliver
 * rammen præcis 24 px for høj, og det var præcis det Bjørn så: «det er for stort
 * og ender i en frame med scroll».
 */
import { describe, expect, it } from 'vitest'
import { HOEJDE_SCRIPT, hoejdeScript } from './WidgetBlock'

describe('højde-scriptets luft', () => {
  it('widget-vejen lægger 24 til — dokumentet har 12 px luft til hver side', () => {
    expect(hoejdeScript(24)).toContain('hoejde: h + 24')
  })

  it('html-fladen lægger 0 til — den er pakket uden luft', () => {
    const s = hoejdeScript(0)
    expect(s).toContain('hoejde: h + 0')
    expect(s).not.toContain('h + 24')
  })

  it('HOEJDE_SCRIPT er widget-varianten, så widget-vejen er uændret', () => {
    expect(HOEJDE_SCRIPT).toBe(hoejdeScript(24))
  })

  it('begge varianter måler body — documentElement ville give et feedback-loop', () => {
    // Målt på KODEN, ikke på hele strengen: scriptets egen kommentar nævner
    // `documentElement.scrollHeight` med vilje (den forklarer hvorfor den ikke
    // bruges), så en naiv `not.toContain` ville måle kommentaren i stedet for
    // målingen. Det var præcis den fejl første udgave af denne test lavede.
    for (const s of [hoejdeScript(0), hoejdeScript(24)]) {
      expect(s).toContain('document.body ? document.body.scrollHeight : 0')
      expect(s).toContain('document.body ? document.body.offsetHeight : 0')
    }
  })
})
